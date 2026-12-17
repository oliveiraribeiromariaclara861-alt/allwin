"""Efeitos sonoros: perceber os da referência e colocar os mesmos tipos no vídeo editado.

Todos os sons são sintetizados aqui mesmo, matematicamente. Não há arquivo de terceiros,
então não existe risco de direito autoral nem de o Instagram silenciar o vídeo.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
_rng = np.random.default_rng(7)


# ---------- síntese ----------

def _env(n: int, attack: float, release: float) -> np.ndarray:
    a = max(1, int(attack * SR))
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, a) ** 2
    t = np.arange(n - a) / SR
    env[a:] = np.exp(-t / max(release, 1e-3))
    return env


def _sweep_lowpass(x: np.ndarray, cutoffs: np.ndarray) -> np.ndarray:
    y = np.zeros_like(x)
    prev = 0.0
    for i in range(len(x)):
        alpha = 1 - np.exp(-2 * np.pi * cutoffs[i] / SR)
        prev += alpha * (x[i] - prev)
        y[i] = prev
    return y


def whoosh(duration: float = 0.42) -> np.ndarray:
    """Vush de transição: ruído com filtro que abre e fecha, pico no meio."""
    n = int(duration * SR)
    noise = _rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    shape = np.sin(np.pi * t) ** 1.5
    cut = 300 + 5200 * shape
    y = _sweep_lowpass(noise, cut)
    y = y - _sweep_lowpass(y, np.full(n, 180.0))  # tira o grave embolado
    y *= shape
    # leve movimento estéreo é feito na mixagem; aqui mono
    return _norm(y, 0.55)


def pop() -> np.ndarray:
    """Pop curtinho para quando algo surge na tela."""
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    freq = 320 + 900 * np.exp(-t / 0.012)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    y = np.sin(phase) * np.exp(-t / 0.025)
    click = _rng.standard_normal(n) * np.exp(-t / 0.0015) * 0.25
    return _norm(y + click, 0.6)


def keys(variants: int = 6) -> list[np.ndarray]:
    """Teclas de teclado mecânico suave, com pequenas variações para soar natural."""
    out = []
    for i in range(variants):
        n = int(0.05 * SR)
        t = np.arange(n) / SR
        tick = np.diff(_rng.standard_normal(n + 1)) * np.exp(-t / (0.0025 + 0.0006 * i))
        thock = np.sin(2 * np.pi * (140 + 25 * i) * t) * np.exp(-t / 0.012) * 0.5
        out.append(_norm(tick * 0.6 + thock, 0.45 + 0.05 * (i % 3)))
    return out


def _norm(y: np.ndarray, peak: float) -> np.ndarray:
    m = np.max(np.abs(y)) or 1.0
    return (y / m * peak).astype(np.float32)


# ---------- leitura da referência ----------

def _read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        if w.getnchannels() > 1:
            data = data.reshape(-1, w.getnchannels()).mean(axis=1)
    return data, sr


def analyze(audio_wav: Path, duration: float, cuts: list[float]) -> dict:
    """Procura batidas curtas e agudas (vush, pop, clique) e rajadas de digitação."""
    x, sr = _read_wav(audio_wav)
    if len(x) < sr // 2:
        return {"on_cuts": 0.0, "per_minute": 0.0, "typing": False, "onsets": 0, "isolated_per_minute": 0.0}
    hi = np.diff(x, prepend=x[0])  # realça os agudos, onde vivem os efeitos
    hop = int(sr * 0.01)
    frames = len(hi) // hop
    energy = np.sqrt(np.mean(hi[: frames * hop].reshape(frames, hop) ** 2, axis=1)) + 1e-6
    base = np.median(energy) + 1e-6
    db = 20 * np.log10(energy / base)
    # início de efeito: subida forte em relação aos 150 ms anteriores e acima do fundo
    onsets = []
    for i in range(15, frames):
        prev = np.median(db[i - 15:i])
        if db[i] > 12 and db[i] - prev > 9 and (not onsets or i - onsets[-1] > 6):
            onsets.append(i)
    times = np.array(onsets) * hop / sr
    near_cut = 0
    for c in cuts:
        if len(times) and np.min(np.abs(times - c)) < 0.3:
            near_cut += 1
    # digitação: vários cliques em sequência, entre 50 e 250 ms de distância
    typing_runs, run = 0, 1
    in_run = np.zeros(len(times), dtype=bool)
    for idx, (a, b) in enumerate(zip(times, times[1:])):
        if 0.05 <= b - a <= 0.25:
            run += 1
            if run == 5:
                typing_runs += 1
            if run >= 3:
                in_run[idx - run + 2: idx + 2] = True
        else:
            run = 1
    # o que sobra, longe de cortes e de digitação, costuma ser pop de texto surgindo
    isolated = 0
    for i, tt in enumerate(times):
        if in_run[i] or any(abs(tt - c) < 0.3 for c in cuts):
            continue
        isolated += 1
    minutes = max(duration / 60, 1e-6)
    return {
        "on_cuts": round(near_cut / len(cuts), 2) if cuts else 0.0,
        "per_minute": round(len(times) / minutes, 1),
        "typing": typing_runs >= 1,
        "isolated_per_minute": round(isolated / minutes, 1),
        "isolated": isolated,
        "onsets": int(len(times)),
    }


# ---------- linha do tempo e mixagem ----------

def build_events(shots, segment_starts: set[int], caption_starts: list[float],
                 word_times: list[tuple[float, str]], sound, out_duration: float) -> list[tuple[float, str]]:
    """Decide onde cada efeito entra, no tempo do vídeo editado."""
    events: list[tuple[float, str]] = []
    if sound.cut_whoosh and len(shots) > 1:
        # Vush onde a fala muda de trecho, e mais alguns cortes até chegar na densidade da referência.
        target = max(1, int(sound.whoosh_per_minute * out_duration / 60))
        chosen = [i for i in range(1, len(shots)) if i in segment_starts]
        rest = [i for i in range(1, len(shots)) if i not in segment_starts]
        if len(chosen) < target and rest:
            step = max(1, len(rest) // max(target - len(chosen), 1))
            chosen += rest[::step][: target - len(chosen)]
        last = -9.0
        for i in sorted(chosen):
            t = shots[i].out_start
            if t - last >= 1.2:  # respiro entre vushes para não cansar
                events.append((max(t - 0.24, 0.0), "whoosh"))
                last = t
    if sound.pop_on_text:
        last = -9.0
        for t in caption_starts:
            if t - last >= 1.5:
                events.append((t, "pop"))
                last = t
    if sound.typing:
        for t, word in word_times:
            n = max(2, min(len(word), 7))
            gap = 0.055
            for k in range(n):
                events.append((t + k * gap + float(_rng.uniform(-0.008, 0.008)), "key"))
    return sorted(e for e in events if 0 <= e[0] < out_duration)


def render_bed(events: list[tuple[float, str]], duration: float, volume: float, target: Path) -> Path:
    """Escreve uma trilha estéreo só com os efeitos, no tamanho exato do vídeo."""
    n = int(duration * SR) + SR
    bed = np.zeros((n, 2), dtype=np.float32)
    lib = {"whoosh": [whoosh(), whoosh(0.36)], "pop": [pop()], "key": keys()}
    gains = {"whoosh": 0.7, "pop": 0.6, "key": 0.38}
    for idx, (t, kind) in enumerate(events):
        bank = lib[kind]
        s = bank[idx % len(bank)] * gains[kind] * volume
        start = int(t * SR)
        end = min(start + len(s), n)
        if kind == "whoosh":  # o vush atravessa de um lado para o outro
            pan = np.linspace(0.25, 0.75, end - start)
        else:
            pan = np.full(end - start, 0.5 + float(_rng.uniform(-0.1, 0.1)))
        bed[start:end, 0] += s[: end - start] * np.sqrt(1 - pan)
        bed[start:end, 1] += s[: end - start] * np.sqrt(pan)
    bed = np.clip(bed[: int(duration * SR)], -1, 1)
    pcm = (bed * 32767).astype(np.int16)
    with wave.open(str(target), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return target
