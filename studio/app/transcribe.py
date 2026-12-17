"""Escuta da fala original com faster-whisper (roda no próprio servidor, sem custo por minuto)."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from . import config

log = logging.getLogger("studio.transcribe")
_model = None
_lock = threading.Lock()


def available() -> bool:
    if not config.WHISPER_ENABLED:
        return False
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _load():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8",
                                  cpu_threads=config.WHISPER_THREADS)
    return _model


def transcribe(audio: Path, on_progress=None, duration: float = 0.0) -> dict:
    """Devolve {'text', 'language', 'words': [{'w','start','end','p'}]} ou vazio se indisponível."""
    if not available():
        return {"text": "", "language": None, "words": [], "engine": None}
    try:
        model = _load()
    except Exception as exc:  # modelo ausente ou sem rede: a edição segue sem transcrição
        log.warning("Não consegui carregar o modelo de escuta: %s", exc)
        return {"text": "", "language": None, "words": [], "engine": None}
    segments, info = model.transcribe(
        str(audio), language=config.WHISPER_LANGUAGE, word_timestamps=True,
        vad_filter=True, beam_size=5,
        # Mantém hesitações ("é...", "hum") na transcrição para que possam ser cortadas.
        initial_prompt="Hum, é... então, tipo, né. Vamos lá.",
    )
    words, texts = [], []
    for seg in segments:
        texts.append(seg.text.strip())
        for w in seg.words or []:
            words.append({"w": w.word.strip(), "start": round(w.start, 3),
                          "end": round(w.end, 3), "p": round(w.probability, 3)})
        if on_progress and duration:
            on_progress(min(seg.end / duration, 1.0))
    return {"text": " ".join(texts).strip(), "language": info.language, "words": words,
            "engine": f"faster-whisper {config.WHISPER_MODEL}"}
