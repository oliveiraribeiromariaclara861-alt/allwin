"""Renderização: recorta cada plano, une, aplica cor, legenda e som no padrão das redes."""
from __future__ import annotations

from pathlib import Path

from . import config
from .edit import Shot
from .media import Probe, hdr_to_sdr_filter, run
from .plan import EditPlan

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


def crop_box(src_w: int, src_h: int, aspect: str, zoom: float, cx: float, cy: float):
    tw, th = SIZES[aspect]
    target = tw / th
    if src_w / src_h > target:
        ch = src_h
        cw = ch * target
    else:
        cw = src_w
        ch = cw / target
    cw, ch = cw / zoom, ch / zoom
    x = min(max(cx * src_w - cw / 2, 0), src_w - cw)
    # Enquadramento com o rosto um pouco acima do centro, como nos bons talking heads.
    y = min(max(cy * src_h - ch * 0.40, 0), src_h - ch)
    return _even(cw), _even(ch), _even(x), _even(y)


def render_shots(src: Path, info: Probe, shots: list[Shot], plan: EditPlan, work: Path,
                 on_progress=None) -> Path:
    tw, th = SIZES[plan.aspect]
    files = []
    for i, sh in enumerate(shots):
        cw, ch, x, y = crop_box(info.width, info.height, plan.aspect, sh.zoom,
                                plan.subject_x, plan.subject_y)
        vf = []
        if info.hdr:
            vf.append(hdr_to_sdr_filter())
        vf += [f"crop={cw}:{ch}:{x}:{y}", f"scale={tw}:{th}:flags=lanczos", "setsar=1",
               "fps=30", "format=yuv420p"]
        fade = min(0.02, sh.dur / 4)
        af = (f"aresample=48000,afade=t=in:d={fade:.3f},"
              f"afade=t=out:st={max(sh.dur - fade, 0):.3f}:d={fade:.3f}")
        out = work / f"shot_{i:04d}.mp4"
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-ss", f"{sh.src_start:.3f}", "-t", f"{sh.dur:.3f}", "-i", str(src),
             "-vf", ",".join(vf), "-af", af,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
             "-video_track_timescale", "30000", str(out)], timeout=1800)
        files.append(out)
        if on_progress:
            on_progress((i + 1) / len(shots))
    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{f.name}'\n" for f in files))
    joined = work / "joined.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-c", "copy", str(joined)], timeout=1800)
    for f in files:
        f.unlink(missing_ok=True)
    return joined


def grade_filter(plan: EditPlan) -> str:
    g = plan.grade
    parts = [f"eq=brightness={g.brightness:.3f}:contrast={g.contrast:.3f}:saturation={g.saturation:.3f}"]
    if abs(g.warmth) > 0.02:
        w = g.warmth
        parts.append(f"colorbalance=rm={0.06*w:.3f}:bm={-0.06*w:.3f}:rh={0.04*w:.3f}:bh={-0.04*w:.3f}")
    if g.black_and_white:
        parts.append("hue=s=0")
    if g.vignette:
        parts.append("vignette=PI/5")
    return ",".join(parts)


def finalize(joined: Path, plan: EditPlan, ass_file: Path | None, out: Path,
             fx_bed: Path | None = None) -> Path:
    vf = grade_filter(plan)
    if ass_file is not None:
        vf += f",ass={ass_file.name}"
    voice = "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", joined.name]
    if fx_bed is not None:
        # Os efeitos entram depois da voz nivelada, e um limitador segura os picos.
        cmd += ["-i", fx_bed.name, "-filter_complex",
                f"[0:v]{vf},format=yuv420p[v];[0:a]{voice}[voice];"
                "[voice][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.94[a]",
                "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-vf", vf + ",format=yuv420p", "-af", voice]
    cmd += ["-c:v", "libx264", "-preset", config.RENDER_PRESET, "-crf", config.RENDER_CRF,
            "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", out.name]
    run(cmd, timeout=3600, cwd=joined.parent)
    return out


def poster(video: Path, out: Path, at: float) -> Path:
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(video),
         "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "4", str(out)], timeout=120)
    return out
