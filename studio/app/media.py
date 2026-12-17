"""Pequenas ferramentas em volta do ffmpeg/ffprobe."""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path


class MediaError(RuntimeError):
    pass


def run(cmd: list[str], timeout: int = 3600, cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-12:])
        raise MediaError(f"ffmpeg falhou ({cmd[0]}): {tail}")
    return proc


@dataclass
class Probe:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    hdr: bool
    codec: str

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def aspect(self) -> float:
        return self.width / self.height if self.height else 1.0


def probe(path: Path) -> Probe:
    proc = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ], timeout=120)
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video:
        raise MediaError("O arquivo não tem trilha de vídeo.")
    audio = any(s.get("codec_type") == "audio" for s in streams)
    w, h = int(video.get("width", 0)), int(video.get("height", 0))
    rotation = 0
    for sd in video.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = int(float(sd["rotation"]))
    if "rotate" in (video.get("tags") or {}):
        rotation = int(video["tags"]["rotate"])
    if abs(rotation) % 180 == 90:
        w, h = h, w
    num, _, den = (video.get("avg_frame_rate") or "30/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    hdr = video.get("color_transfer") in {"smpte2084", "arib-std-b67"}
    return Probe(duration, w, h, fps or 30.0, audio, hdr, video.get("codec_name", "?"))


def hdr_to_sdr_filter() -> str:
    """Tonemapping para vídeos HDR do iPhone (HLG / Dolby Vision)."""
    return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


_FLOAT = r"(-?\d+(?:\.\d+)?)"


def color_stats(path: Path, probe_info: Probe, samples: int = 24) -> dict:
    """Médias de luz, contraste, saturação e temperatura a partir de quadros espalhados."""
    fps = max(samples / max(probe_info.duration, 1.0), 0.05)
    vf = f"fps={fps:.4f},scale=320:-2"
    if probe_info.hdr:
        vf = hdr_to_sdr_filter() + "," + vf
    vf += ",signalstats,metadata=print:file=-"
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an",
                "-vf", vf, "-f", "null", "-"], timeout=900)
    keys = {"YAVG": [], "YLOW": [], "YHIGH": [], "SATAVG": [], "UAVG": [], "VAVG": []}
    for m in re.finditer(r"lavfi\.signalstats\.(\w+)=" + _FLOAT, proc.stdout):
        if m.group(1) in keys:
            keys[m.group(1)].append(float(m.group(2)))
    avg = {k: (sum(v) / len(v) if v else None) for k, v in keys.items()}
    if avg["YAVG"] is None:
        return {"brightness": 0.5, "contrast": 0.6, "saturation": 0.25, "warmth": 0.0}
    return {
        "brightness": round(avg["YAVG"] / 255, 4),
        "contrast": round((avg["YHIGH"] - avg["YLOW"]) / 255, 4),
        "saturation": round(avg["SATAVG"] / 128, 4),
        # V (vermelho) acima de U (azul) indica imagem quente.
        "warmth": round((avg["VAVG"] - avg["UAVG"]) / 128, 4),
    }


def scene_cuts(path: Path, probe_info: Probe, threshold: float = 0.32) -> list[float]:
    vf = "fps=12,scale=256:-2"
    if probe_info.hdr:
        vf = hdr_to_sdr_filter() + "," + vf
    vf += f",select='gt(scene,{threshold})',showinfo"
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an",
                "-vf", vf, "-f", "null", "-"], timeout=900)
    times = [float(t) for t in re.findall(r"pts_time:" + _FLOAT, proc.stderr)]
    cleaned: list[float] = []
    for t in times:
        if not cleaned or t - cleaned[-1] > 0.25:
            cleaned.append(t)
    return cleaned


def mean_volume(path: Path) -> float:
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                "-af", "volumedetect", "-f", "null", "-"], timeout=900)
    m = re.search(r"mean_volume:\s*" + _FLOAT, proc.stderr)
    return float(m.group(1)) if m else -30.0


def silences(path: Path, noise_db: float, min_dur: float) -> list[tuple[float, float]]:
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                "-af", f"silencedetect=noise={noise_db:.1f}dB:d={min_dur:.2f}",
                "-f", "null", "-"], timeout=900)
    out: list[tuple[float, float]] = []
    start = None
    for line in proc.stderr.splitlines():
        m = re.search(r"silence_start:\s*" + _FLOAT, line)
        if m:
            start = max(float(m.group(1)), 0.0)
            continue
        m = re.search(r"silence_end:\s*" + _FLOAT, line)
        if m and start is not None:
            out.append((start, float(m.group(1))))
            start = None
    if start is not None:
        out.append((start, float("inf")))
    return out


def extract_frames(path: Path, probe_info: Probe, out_dir: Path, count: int, prefix: str,
                   width: int = 512) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    dur = max(probe_info.duration, 0.5)
    for i in range(count):
        t = dur * (i + 0.5) / count
        target = out_dir / f"{prefix}_{i:02d}.jpg"
        vf = f"scale={width}:-2"
        if probe_info.hdr:
            vf = hdr_to_sdr_filter() + "," + vf
        try:
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}",
                 "-i", str(path), "-frames:v", "1", "-vf", vf, "-q:v", "4", str(target)],
                timeout=120)
            if target.exists():
                frames.append(target)
        except MediaError:
            continue
    return frames


def extract_audio(path: Path, target: Path, rate: int = 16000) -> Path:
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
         "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(target)], timeout=900)
    return target
