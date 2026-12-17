"""Olhar de diretora: Claude vê a referência e escreve o plano de edição.

Opcional. Qualquer falha devolve None e o estúdio segue com o plano matemático.
"""
from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

from . import config
from .plan import EditPlan

log = logging.getLogger("studio.ai")

SYSTEM = """Você é a diretora de edição do ALL WIN STUDIO, a plataforma particular de vídeos da Maria Clara.
Recebe quadros de um vídeo de REFERÊNCIA (o estilo que ela quer reproduzir), quadros do vídeo ORIGINAL
(ela falando para a câmera), as medições técnicas dos dois, a transcrição da fala e as instruções dela.
Sua tarefa é devolver um plano de edição que reproduza a linguagem visual da referência usando o material original.

Como decidir:
- Ritmo: use as medições de cortes da referência como base para pace_seconds.
- Zoom: em vídeos de fala, cortes rápidos costumam alternar enquadramento aberto e fechado (punch).
- Legendas: observe se a referência tem texto na tela; copie posição, caixa alta, cor e densidade de palavras.
- Cor: compare luz, contraste, saturação e temperatura das medições e descreva o ajuste em grade.
- subject_x e subject_y: onde está o rosto dela nos quadros do original, para o recorte não cortar a cabeça.
- As instruções da Maria Clara têm prioridade sobre a referência.
- summary e notes em português do Brasil, frases curtas, tom caloroso e direto, sem travessões."""


def _img(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}


def direct_plan(ref_frames: list[Path], orig_frames: list[Path], metrics: dict,
                transcript: str, instructions: str, draft: EditPlan) -> EditPlan | None:
    if not config.AI_ENABLED or not config.ANTHROPIC_API_KEY:
        return None
    try:
        import anthropic
    except ImportError:
        log.warning("SDK anthropic ausente; seguindo sem IA de visão")
        return None

    content: list[dict] = [{"type": "text", "text": "QUADROS DA REFERÊNCIA, em ordem:"}]
    content += [_img(p) for p in ref_frames]
    content.append({"type": "text", "text": "QUADROS DO ORIGINAL:"})
    content += [_img(p) for p in orig_frames]
    content.append({"type": "text", "text": (
        "MEDIÇÕES TÉCNICAS:\n" + json.dumps(metrics, ensure_ascii=False, indent=1) +
        "\n\nTRANSCRIÇÃO DA FALA ORIGINAL (pode estar vazia):\n" + (transcript[:6000] or "(sem transcrição)") +
        "\n\nINSTRUÇÕES DA MARIA CLARA:\n" + (instructions.strip() or "(nenhuma)") +
        "\n\nPLANO MATEMÁTICO DE PARTIDA (ajuste o que os quadros mostrarem):\n" + draft.model_dump_json(indent=1)
    )})

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    try:
        response = client.messages.parse(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": content}],
            output_format=EditPlan,
        )
    except anthropic.RateLimitError:
        log.warning("Limite de uso da IA atingido; seguindo com plano matemático")
        return None
    except anthropic.APIStatusError as exc:
        log.warning("IA recusou a chamada (%s); seguindo com plano matemático", exc.status_code)
        return None
    except anthropic.APIConnectionError:
        log.warning("Sem conexão com a IA; seguindo com plano matemático")
        return None
    except ValueError as exc:  # resposta fora do formato (pydantic.ValidationError herda de ValueError)
        log.warning("Plano da IA fora do formato: %s", exc)
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        log.warning("IA não devolveu plano (stop_reason=%s)", response.stop_reason)
        return None
    plan: EditPlan = response.parsed_output
    plan.notes.append("Plano dirigido pela IA de visão a partir dos quadros da referência.")
    return plan.clamp()
