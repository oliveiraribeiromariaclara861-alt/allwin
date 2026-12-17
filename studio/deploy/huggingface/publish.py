"""Publica o ALL WIN STUDIO num Hugging Face Space (Docker, CPU gratuita).

Uso:
  HF_TOKEN=... STUDIO_ACCESS_CODE=... python deploy/huggingface/publish.py [nome-do-espaco]

Variáveis:
  HF_TOKEN              token do Hugging Face com permissão de escrita (obrigatório)
  STUDIO_ACCESS_CODE    código para entrar no estúdio (obrigatório)
  STUDIO_SECRET_KEY     assinatura do acesso salvo no iPhone (opcional; sem ela, é gerada uma nova
                        a cada publicação e você digita o código de novo)
  ANTHROPIC_API_KEY     liga a IA de visão (opcional, pago por vídeo)
  SPACE_PRIVATE         "true" para espaço privado (exige login no Hugging Face para abrir)
"""
from __future__ import annotations

import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

STUDIO = Path(__file__).resolve().parents[2]
FILES = ["Dockerfile", "requirements.txt", ".dockerignore", "app", "web"]


def main() -> int:
    token = os.environ.get("HF_TOKEN", "").strip()
    code = os.environ.get("STUDIO_ACCESS_CODE", "").strip()
    if not token or not code:
        print("Faltam segredos: HF_TOKEN e STUDIO_ACCESS_CODE precisam estar configurados.")
        return 1
    if len(code) < 6:
        print("O código de acesso precisa ter pelo menos 6 caracteres.")
        return 1
    name = (sys.argv[1] if len(sys.argv) > 1 else "") or os.environ.get("SPACE_NAME") or "allwin-studio"
    private = os.environ.get("SPACE_PRIVATE", "false").lower() == "true"

    api = HfApi(token=token)
    user = api.whoami()["name"]
    repo_id = f"{user}/{name}"
    print(f"Publicando em https://huggingface.co/spaces/{repo_id}")
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", private=private, exist_ok=True)

    secret_key = os.environ.get("STUDIO_SECRET_KEY", "").strip() or secrets.token_hex(32)
    api.add_space_secret(repo_id, "ACCESS_CODE", code)
    api.add_space_secret(repo_id, "SECRET_KEY", secret_key)
    if os.environ.get("ANTHROPIC_API_KEY", "").strip():
        api.add_space_secret(repo_id, "ANTHROPIC_API_KEY", os.environ["ANTHROPIC_API_KEY"].strip())
    api.add_space_variable(repo_id, "RETENTION_DAYS", "3")

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for item in FILES:
            src = STUDIO / item
            if src.is_dir():
                shutil.copytree(src, out / item, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            elif src.exists():
                shutil.copy2(src, out / item)
        shutil.copy2(Path(__file__).with_name("SPACE_README.md"), out / "README.md")
        api.upload_folder(repo_id=repo_id, repo_type="space", folder_path=str(out),
                          commit_message="Publicação automática do ALL WIN STUDIO",
                          delete_patterns=["app/**", "web/**"])

    host = repo_id.replace("/", "-").replace("_", "-").replace(".", "-").lower()
    print("Pronto. O Hugging Face vai montar o estúdio agora (leva de 5 a 15 minutos).")
    print(f"Endereço para abrir no iPhone: https://{host}.hf.space")
    return 0


if __name__ == "__main__":
    sys.exit(main())
