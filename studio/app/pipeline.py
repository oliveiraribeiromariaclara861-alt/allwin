"""O caminho completo de uma edição, do envio ao vídeo pronto."""
from __future__ import annotations

import json
import logging
import shutil
import statistics
import time

from . import ai, config, jobs, storage, transcribe
from .edit import build_ass, build_shots, build_srt, remap_words, slug, speech_segments
from .media import (MediaError, color_stats, extract_audio, extract_frames, mean_volume, probe,
                    scene_cuts, silences)
from .plan import apply_instructions, heuristic_plan
from .render import finalize, poster, render_shots

log = logging.getLogger("studio.pipeline")

STAGES = [
    ("Lendo os arquivos", 0.03),
    ("Estudando a referência", 0.15),
    ("Ouvindo sua fala", 0.40),
    ("Desenhando a edição", 0.48),
    ("Montando os cortes", 0.85),
    ("Cor, legenda e som", 0.97),
    ("Pronto", 1.0),
]


def _stage(jid: str, idx: int, frac: float = 0.0, **extra):
    name, end = STAGES[idx]
    start = STAGES[idx - 1][1] if idx else 0.0
    jobs.update(jid, stage=name, progress=round(start + (end - start) * frac, 4), **extra)


def analyze_reference(path, info, work) -> dict:
    cuts = scene_cuts(path, info)
    bounds = [0.0] + cuts + [info.duration]
    shots = [b - a for a, b in zip(bounds, bounds[1:]) if b - a > 0.2]
    vol_ratio = 0.0
    if info.has_audio:
        mv = mean_volume(path)
        sil = silences(path, max(min(mv - 14, -25), -50), 0.3)
        total = sum(min(e, info.duration) - s for s, e in sil)
        vol_ratio = total / info.duration if info.duration else 0
    return {
        "probe": info.as_dict(),
        "cuts": len(cuts),
        "cuts_per_minute": round(len(cuts) / max(info.duration / 60, 1e-6), 1),
        "avg_shot": round(statistics.mean(shots), 2) if shots else info.duration,
        "median_shot": round(statistics.median(shots), 2) if shots else info.duration,
        "silence_ratio": round(vol_ratio, 3),
        "color": color_stats(path, info),
    }


def process(job: dict):
    jid = job["id"]
    work = config.JOBS_DIR / jid
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    _stage(jid, 0)
    original = storage.upload_path(job["original"])
    reference = storage.upload_path(job["reference"])
    oinfo, rinfo = probe(original), probe(reference)
    if not oinfo.has_audio:
        raise MediaError("Sua gravação chegou sem áudio. Envie o vídeo com a fala.")
    if oinfo.duration > 60 * 30:
        raise MediaError("Por enquanto o estúdio edita gravações de até 30 minutos.")

    _stage(jid, 1, 0.1)
    ref = analyze_reference(reference, rinfo, work)
    _stage(jid, 1, 0.7)
    orig_metrics = {"probe": oinfo.as_dict(), "color": color_stats(original, oinfo)}
    ref_frames = extract_frames(reference, rinfo, work / "frames", 8, "ref")
    orig_frames = extract_frames(original, oinfo, work / "frames", 2, "orig")
    _stage(jid, 1, 1.0, data={"reference": ref})

    _stage(jid, 2, 0.02)
    audio = extract_audio(original, work / "voice.wav")
    mv = mean_volume(audio)
    noise = max(min(mv - 16, -28), -52)
    sil = silences(audio, noise, 0.12)
    heard = transcribe.transcribe(audio, lambda f: _stage(jid, 2, 0.05 + 0.95 * f), oinfo.duration)
    audio.unlink(missing_ok=True)
    (work / "transcript.json").write_text(json.dumps(heard, ensure_ascii=False))
    _stage(jid, 2, 1.0, data={"transcript": heard["text"][:4000],
                              "transcript_engine": heard["engine"] or "indisponível"})

    _stage(jid, 3, 0.1)
    plan = heuristic_plan(ref, orig_metrics, bool(heard["words"]))
    plan = apply_instructions(plan, job["instructions"])
    directed = ai.direct_plan(ref_frames, orig_frames,
                              {"referencia": ref, "original": orig_metrics},
                              heard["text"], job["instructions"], plan)
    if directed:
        plan = apply_instructions(directed, job["instructions"])
    if not heard["words"] and plan.captions.enabled:
        plan.captions.enabled = False
        plan.notes.append("Legendas desligadas: a transcrição não está ativa neste servidor.")
    shutil.rmtree(work / "frames", ignore_errors=True)
    (work / "plan.json").write_text(plan.model_dump_json(indent=2))
    _stage(jid, 3, 1.0, data={"plan": plan.model_dump(), "ai": bool(directed)})

    segments = speech_segments(oinfo.duration, sil, plan, heard["words"])
    shots = build_shots(segments, plan)
    joined = render_shots(original, oinfo, shots, plan, work,
                          on_progress=lambda f: _stage(jid, 4, f))

    _stage(jid, 5, 0.1)
    words = remap_words(heard["words"], shots)
    ass = None
    from .render import SIZES
    w, h = SIZES[plan.aspect]
    if plan.captions.enabled and words:
        ass = work / "captions.ass"
        ass.write_text(build_ass(words, plan, w, h), encoding="utf-8")
    if words:
        (work / "legendas.srt").write_text(build_srt(words), encoding="utf-8")
    name = f"allwin-{slug(heard['text'][:40]) if heard['text'] else jid}.mp4"
    final = finalize(joined, plan, ass, work / "final.mp4")
    joined.unlink(missing_ok=True)
    finfo = probe(final)
    poster(final, work / "poster.jpg", min(1.0, finfo.duration / 3))
    storage.publish(jid, final)

    _stage(jid, 6, 1.0, data={
        "result": {"filename": name, "duration": round(finfo.duration, 2),
                   "width": finfo.width, "height": finfo.height,
                   "original_duration": round(oinfo.duration, 2),
                   "shots": len(shots), "has_srt": bool(words),
                   "seconds": round(time.time() - t0, 1)},
    })
    jobs.update(jid, status="done", message="")
