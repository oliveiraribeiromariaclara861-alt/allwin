"""O plano de edição: o que a referência ensina, traduzido em decisões concretas."""
from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field


class CaptionStyle(BaseModel):
    enabled: bool = Field(description="Queimar legendas animadas no vídeo final")
    position: Literal["bottom", "center", "top"] = "bottom"
    uppercase: bool = False
    words_per_caption: int = Field(3, description="Palavras por bloco de legenda, entre 1 e 7")
    size: Literal["small", "medium", "large"] = "medium"
    text_color: str = Field("#FFFFFF", description="Cor do texto em hexadecimal")
    highlight_color: str = Field("#D4AF6A", description="Cor da palavra falada no momento")
    box: bool = Field(False, description="Caixa escura atrás do texto")
    animation: Literal["pop", "typewriter"] = Field(
        "pop", description="pop: o bloco surge inteiro; typewriter: as palavras surgem uma a uma, como digitadas")


class SoundPlan(BaseModel):
    cut_whoosh: bool = Field(False, description="Vush nas trocas de cena")
    whoosh_per_minute: float = Field(6.0, description="Quantos vushes por minuto, de 1 a 30")
    pop_on_text: bool = Field(False, description="Pop quando um texto novo aparece na tela")
    typing: bool = Field(False, description="Som de teclado enquanto a legenda é digitada")
    volume: float = Field(1.0, description="Volume dos efeitos em relação à voz, de 0.3 a 1.6")


class Grade(BaseModel):
    brightness: float = Field(0.0, description="Ajuste de luz, de -0.15 a 0.15")
    contrast: float = Field(1.0, description="Multiplicador de contraste, de 0.8 a 1.4")
    saturation: float = Field(1.0, description="Multiplicador de saturação, 0 a 1.8")
    warmth: float = Field(0.0, description="Temperatura, de -1 (frio) a 1 (quente)")
    vignette: bool = False
    black_and_white: bool = False


class EditPlan(BaseModel):
    summary: str = Field(description="Em português, duas ou três frases descrevendo o estilo da referência")
    aspect: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
    pace_seconds: float = Field(2.5, description="Duração média de cada plano no vídeo final, em segundos")
    remove_silences: bool = True
    max_pause: float = Field(0.25, description="Silêncio máximo preservado entre frases, em segundos")
    remove_fillers: bool = True
    zoom_style: Literal["none", "subtle", "punch"] = "subtle"
    zoom_strength: float = Field(1.12, description="Zoom dos planos fechados, de 1.0 a 1.35")
    subject_x: float = Field(0.5, description="Centro horizontal da pessoa no vídeo original, 0 a 1")
    subject_y: float = Field(0.42, description="Altura do rosto no vídeo original, 0 a 1")
    captions: CaptionStyle = CaptionStyle(enabled=True)
    grade: Grade = Grade()
    sound: SoundPlan = SoundPlan()
    notes: list[str] = Field(default_factory=list, description="Observações curtas sobre as escolhas")

    def clamp(self) -> "EditPlan":
        g = self.grade
        g.brightness = _c(g.brightness, -0.15, 0.15)
        g.contrast = _c(g.contrast, 0.8, 1.4)
        g.saturation = _c(g.saturation, 0.0, 1.8)
        g.warmth = _c(g.warmth, -1.0, 1.0)
        self.pace_seconds = _c(self.pace_seconds, 0.8, 12.0)
        self.max_pause = _c(self.max_pause, 0.05, 1.5)
        self.zoom_strength = _c(self.zoom_strength, 1.0, 1.35)
        self.subject_x = _c(self.subject_x, 0.0, 1.0)
        self.subject_y = _c(self.subject_y, 0.0, 1.0)
        self.captions.words_per_caption = int(_c(self.captions.words_per_caption, 1, 7))
        self.sound.whoosh_per_minute = _c(self.sound.whoosh_per_minute, 1.0, 30.0)
        self.sound.volume = _c(self.sound.volume, 0.3, 1.6)
        if self.sound.typing:
            self.captions.animation = "typewriter"
        for attr in ("text_color", "highlight_color"):
            val = getattr(self.captions, attr)
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", val or ""):
                setattr(self.captions, attr, "#FFFFFF" if attr == "text_color" else "#D4AF6A")
        return self


def _c(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def aspect_from_size(w: int, h: int) -> str:
    r = w / h if h else 1
    options = {"9:16": 9 / 16, "4:5": 4 / 5, "1:1": 1.0, "16:9": 16 / 9}
    return min(options, key=lambda k: abs(options[k] - r))


def heuristic_plan(ref: dict, orig: dict, has_transcript: bool) -> EditPlan:
    """Plano feito só com números: ritmo de cortes, luz, cor e formato da referência."""
    pace = ref.get("median_shot") or ref.get("avg_shot") or 3.0
    pace = _c(pace, 1.0, 8.0)
    rc, oc = ref["color"], orig["color"]
    grade = Grade(
        brightness=(rc["brightness"] - oc["brightness"]) * 0.7,
        contrast=(rc["contrast"] / oc["contrast"]) if min(oc["contrast"], rc["contrast"]) > 0.05 else 1.0,
        saturation=(rc["saturation"] / oc["saturation"]) if oc["saturation"] > 0.02 else 1.0,
        warmth=(rc["warmth"] - oc["warmth"]) * 6,
        black_and_white=rc["saturation"] < 0.03,
    )
    if pace < 2.2:
        zoom, strength = "punch", 1.22
    elif pace < 4.5:
        zoom, strength = "subtle", 1.12
    else:
        zoom, strength = "none", 1.0
    ref_pause = ref.get("silence_ratio", 0.1)
    vertical = ref["probe"]["height"] > ref["probe"]["width"]
    tone = "acelerado" if pace < 2.2 else "equilibrado" if pace < 4.5 else "contemplativo"
    summary = (f"Referência com ritmo {tone}: um corte a cada {pace:.1f}s em média, "
               f"formato {aspect_from_size(ref['probe']['width'], ref['probe']['height'])}. "
               f"Luz {'clara' if rc['brightness'] > 0.5 else 'baixa'}, "
               f"cores {'vivas' if rc['saturation'] > 0.3 else 'contidas'} e "
               f"temperatura {'quente' if rc['warmth'] > 0.02 else 'fria' if rc['warmth'] < -0.02 else 'neutra'}.")
    fx = ref.get("sfx") or {}
    sound = SoundPlan(
        cut_whoosh=fx.get("on_cuts", 0) >= 0.4 and ref.get("cuts", 0) >= 3,
        whoosh_per_minute=max(ref.get("cuts_per_minute", 6) * fx.get("on_cuts", 0), 3),
        pop_on_text=fx.get("isolated", 0) >= 3 and fx.get("isolated_per_minute", 0) >= 6,
        typing=bool(fx.get("typing")),
    )
    heard = [n for n, on in (("vush nos cortes", sound.cut_whoosh), ("pops", sound.pop_on_text),
                             ("teclado", sound.typing)) if on]
    if heard:
        summary += " No som, ouvi efeitos: " + ", ".join(heard) + "."
    plan = EditPlan(
        summary=summary,
        sound=sound,
        aspect=aspect_from_size(ref["probe"]["width"], ref["probe"]["height"]),
        pace_seconds=pace,
        remove_silences=True,
        max_pause=0.15 if ref_pause < 0.08 else 0.3,
        zoom_style=zoom,
        zoom_strength=strength,
        captions=CaptionStyle(enabled=has_transcript and vertical, uppercase=pace < 2.2,
                              words_per_caption=2 if pace < 2.2 else 3),
        grade=grade,
        notes=["Plano calculado pela análise de imagem e som (sem IA de visão)."],
    )
    return plan.clamp()


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


COLORS = {
    "dourad": ("#D4AF6A", "dourado"), "ouro": ("#D4AF6A", "dourado"), "amarel": ("#FFD84D", "amarelo"),
    "branc": ("#FFFFFF", "branco"), "vermelh": ("#E0393E", "vermelho"), "vinho": ("#8C1C34", "vinho"),
    "bege": ("#E8DCC8", "bege"), "rosa": ("#F29CB4", "rosa"), "azul": ("#4DA3FF", "azul"),
    "verde": ("#4CD38A", "verde"),
}


def apply_instructions(plan: EditPlan, instructions: str) -> EditPlan:
    """Pedidos explícitos da Maria Clara sempre vencem a leitura automática."""
    t = _norm(instructions or "")
    if not t.strip():
        return plan
    applied = []
    if re.search(r"sem legenda|nao (quero|coloque|coloca|por) legenda", t):
        plan.captions.enabled = False; applied.append("sem legendas")
    elif "legenda" in t:
        plan.captions.enabled = True; applied.append("com legendas")
        for key, (hexv, label) in COLORS.items():
            if re.search(r"legenda[s]?\s+(\w+\s+)?" + key, t):
                plan.captions.highlight_color = hexv; applied.append(f"destaque {label}")
                break
        if re.search(r"maiuscul|caixa alta", t):
            plan.captions.uppercase = True
        if re.search(r"(legenda[s]? )?(no )?centro|centraliz", t):
            plan.captions.position = "center"
        if re.search(r"legenda[s]? (grande|maior)", t):
            plan.captions.size = "large"
    snd = plan.sound
    if re.search(r"sem (efeito|barulh|som de)", t):
        snd.cut_whoosh = snd.pop_on_text = snd.typing = False; applied.append("sem efeitos sonoros")
    else:
        if re.search(r"(efeito|barulh|som|sons)[^,.]{0,25}(corte|transic|troca)|\b(v|w)u+s+h?\b|whoosh|swoosh", t):
            snd.cut_whoosh = True; applied.append("vush nos cortes")
        if re.search(r"\bpops?\b|(barulh|som|efeito)[^,.]{0,30}(aparece|surge|texto|tela)", t):
            snd.pop_on_text = True; applied.append("pop quando algo aparece")
        if re.search(r"digit|teclad|teclas|maquina de escrever", t):
            snd.typing = True
            plan.captions.enabled = True
            plan.captions.animation = "typewriter"
            applied.append("som de teclado com legenda digitada")
        if re.search(r"(com|quero|coloca\w*|adiciona\w*) (efeitos|barulhos|sons)\b", t) and not (
                snd.cut_whoosh or snd.pop_on_text or snd.typing):
            snd.cut_whoosh = snd.pop_on_text = True; applied.append("efeitos sonoros")
        if re.search(r"efeitos? (mais )?(baix|suave|discret)", t):
            snd.volume = 0.6
        if re.search(r"efeitos? (mais )?(alt|fort)", t):
            snd.volume = 1.3
    if "preto e branco" in t or "p&b" in t:
        plan.grade.black_and_white = True; applied.append("preto e branco")
    if "sem zoom" in t:
        plan.zoom_style, plan.zoom_strength = "none", 1.0; applied.append("sem zoom")
    elif re.search(r"\bzoom", t) and plan.zoom_style == "none":
        plan.zoom_style, plan.zoom_strength = "punch", 1.2; applied.append("zoom")
    if re.search(r"mais (rapido|dinamico|acelerado|agil)|ritmo (rapido|acelerado)", t):
        plan.pace_seconds *= 0.7; plan.max_pause = min(plan.max_pause, 0.15); applied.append("mais dinâmico")
    if re.search(r"mais (lento|calmo|suave)|ritmo (lento|calmo)", t):
        plan.pace_seconds *= 1.4; applied.append("mais calmo")
    if re.search(r"(manter|mantenha|preservar|nao cortar|sem cortar) (as )?(pausas|silencio)", t):
        plan.remove_silences = False; applied.append("pausas preservadas")
    if re.search(r"\b(vertical|reels|stories|tiktok|9:16|9x16)\b", t):
        plan.aspect = "9:16"
    elif re.search(r"\b(horizontal|youtube|16:9|16x9)\b", t):
        plan.aspect = "16:9"
    elif re.search(r"\b(quadrado|1:1)\b", t):
        plan.aspect = "1:1"
    elif re.search(r"\b(4:5|feed)\b", t):
        plan.aspect = "4:5"
    if re.search(r"mais (quente|dourad)", t):
        plan.grade.warmth += 0.35; applied.append("mais quente")
    if re.search(r"mais (frio|azulad)", t):
        plan.grade.warmth -= 0.35
    if re.search(r"mais (claro|luminoso|iluminado)", t):
        plan.grade.brightness += 0.05
    if re.search(r"mais (escuro|dramatico)", t):
        plan.grade.brightness -= 0.04; plan.grade.contrast += 0.1; plan.grade.vignette = True
    if applied:
        plan.notes.append("Seus pedidos aplicados: " + ", ".join(applied) + ".")
    return plan.clamp()
