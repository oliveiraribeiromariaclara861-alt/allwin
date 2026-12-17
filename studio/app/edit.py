"""Do som à timeline: onde cortar, quanto durar cada plano e onde nasce cada legenda."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .plan import EditPlan

FILLERS = {"hum", "humm", "hmm", "ahn", "an", "eh", "eee", "ee", "aa", "aaa", "uh", "uhm", "um",
           "hã", "ãh", "éé", "ééé", "é...", "ã", "ah"}


@dataclass
class Shot:
    src_start: float
    src_end: float
    zoom: float
    out_start: float = 0.0

    @property
    def dur(self) -> float:
        return self.src_end - self.src_start


def speech_segments(duration: float, silences: list[tuple[float, float]], plan: EditPlan,
                    words: list[dict]) -> list[tuple[float, float]]:
    """Trechos que ficam: a fala, com um respiro curto entre frases."""
    if not plan.remove_silences:
        keep = [(0.0, duration)]
    else:
        pad = min(plan.max_pause / 2, 0.2)
        keep, cursor = [], 0.0
        for s, e in silences:
            e = min(e, duration)
            # Se o silêncio cabe no respiro permitido, ele fica.
            if e - s <= plan.max_pause:
                continue
            if s - cursor > 0:
                keep.append((max(cursor - pad, 0.0), min(s + pad, duration)))
            cursor = e
        if cursor < duration:
            keep.append((max(cursor - pad, 0.0), duration))
        keep = _merge(keep, gap=0.12)
        keep = [(s, e) for s, e in keep if e - s >= 0.3]
        if not keep:  # nada passou no filtro: melhor devolver o vídeo inteiro do que vazio
            keep = [(0.0, duration)]
    if plan.remove_fillers and words:
        cuts = [(w["start"], w["end"]) for w in words if _is_filler(w["w"]) and w["end"] - w["start"] < 1.5]
        if cuts:
            keep = _subtract(keep, cuts)
            keep = [(s, e) for s, e in keep if e - s >= 0.25]
    return keep


def _is_filler(word: str) -> bool:
    w = re.sub(r"[^\wà-ú.]", "", word.lower()).strip(".")
    return w in FILLERS or bool(re.fullmatch(r"(h?[aeéã]+h?|hu?m+|u+h?m*)", w))


def _merge(spans, gap):
    spans = sorted(spans)
    out = []
    for s, e in spans:
        if out and s - out[-1][1] <= gap:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def _subtract(keep, cuts):
    out = []
    for s, e in keep:
        pieces = [(s, e)]
        for cs, ce in cuts:
            nxt = []
            for ps, pe in pieces:
                if ce <= ps or cs >= pe:
                    nxt.append((ps, pe))
                    continue
                if cs > ps:
                    nxt.append((ps, cs))
                if ce < pe:
                    nxt.append((ce, pe))
            pieces = nxt
        out.extend(pieces)
    return out


def build_shots(segments: list[tuple[float, float]], plan: EditPlan) -> list[Shot]:
    """Fatia a fala no ritmo da referência e alterna enquadramentos para dar vida aos cortes."""
    if plan.zoom_style == "none":
        levels = [1.0]
    elif plan.zoom_style == "subtle":
        levels = [1.0, 1.0 + (plan.zoom_strength - 1.0) * 0.6]
    else:
        levels = [1.0, plan.zoom_strength, 1.0 + (plan.zoom_strength - 1.0) * 0.5]
    shots: list[Shot] = []
    pace = plan.pace_seconds
    for s, e in segments:
        length = e - s
        n = max(1, round(length / pace))
        if length / n < 0.8:
            n = max(1, int(length / 0.8))
        step = length / n
        for i in range(n):
            shots.append(Shot(s + i * step, s + (i + 1) * step, 1.0))
    for i, shot in enumerate(shots):
        shot.zoom = levels[i % len(levels)]
    t = 0.0
    for shot in shots:
        shot.out_start = t
        t += shot.dur
    return shots


def remap_words(words: list[dict], shots: list[Shot]) -> list[dict]:
    """Leva cada palavra do tempo do original para o tempo do vídeo editado."""
    out = []
    for w in words:
        if _is_filler(w["w"]):
            continue
        mid = (w["start"] + w["end"]) / 2
        for sh in shots:
            if sh.src_start <= mid < sh.src_end:
                start = sh.out_start + max(w["start"], sh.src_start) - sh.src_start
                end = sh.out_start + min(w["end"], sh.src_end) - sh.src_start
                out.append({"w": w["w"], "start": start, "end": max(end, start + 0.08)})
                break
    return out


def _ass_color(hexv: str) -> str:
    r, g, b = hexv[1:3], hexv[3:5], hexv[5:7]
    return f"&H00{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(t, 0)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def build_ass(words: list[dict], plan: EditPlan, width: int, height: int) -> str:
    cap = plan.captions
    base = min(width, height)
    size = {"small": 0.055, "medium": 0.075, "large": 0.085}[cap.size] * base
    align = {"bottom": 2, "center": 5, "top": 8}[cap.position]
    margin_v = int(height * (0.2 if cap.position == "bottom" and height > width else 0.08))
    border_style = 3 if cap.box else 1
    outline = max(2, int(size * 0.07)) if not cap.box else int(size * 0.25)
    fonts = "Montserrat"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{fonts},{size:.0f},{_ass_color(cap.text_color)},&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,1,0,{border_style},{outline},0,{align},{int(width*0.08)},{int(width*0.08)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    hi = _ass_color(cap.highlight_color)
    typewriter = cap.animation == "typewriter"
    for chunk in caption_chunks(words, cap.words_per_caption):
        texts = [_up(w["w"], cap.uppercase).replace("{", "").replace("}", "") for w in chunk]
        for i, w in enumerate(chunk):
            start = w["start"]
            end = chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"] + 0.25
            parts = []
            for j, txt in enumerate(texts):
                if j == i:
                    parts.append(f"{{\\c{hi}}}{txt}{{\\r}}")
                elif typewriter and j > i:
                    # palavras ainda não digitadas ocupam o lugar, invisíveis, para o texto não pular
                    parts.append(f"{{\\alpha&HFF&}}{txt}{{\\r}}")
                else:
                    parts.append(txt)
            pop = "{\\fscx92\\fscy92\\t(0,80,\\fscx100\\fscy100)}" if i == 0 and not typewriter else ""
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Main,,0,0,0,,{pop}{' '.join(parts)}")
    return header + "\n".join(lines) + "\n"


def caption_chunks(words: list[dict], n: int) -> list[list[dict]]:
    return list(_chunks(words, n))


def _up(s: str, upper: bool) -> str:
    return s.upper() if upper else s


def _chunks(words: list[dict], n: int):
    chunk: list[dict] = []
    for w in words:
        if chunk and (len(chunk) >= n or w["start"] - chunk[-1]["end"] > 0.6):
            yield chunk
            chunk = []
        chunk.append(w)
        if re.search(r"[.!?]$", w["w"]):
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def build_srt(words: list[dict]) -> str:
    def ts(t):
        h, rem = divmod(max(t, 0), 3600)
        m, s = divmod(rem, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    out = []
    for i, chunk in enumerate(_chunks(words, 7), 1):
        text = " ".join(w["w"] for w in chunk)
        out.append(f"{i}\n{ts(chunk[0]['start'])} --> {ts(chunk[-1]['end'])}\n{text}\n")
    return "\n".join(out)


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()[:40] or "video"
