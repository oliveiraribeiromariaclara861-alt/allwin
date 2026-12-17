"""Configuração do ALL WIN STUDIO, lida das variáveis de ambiente."""
import os
import secrets
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "sim", "yes", "on"}


DATA_DIR = Path(os.getenv("DATA_DIR", "/data")).resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
JOBS_DIR = DATA_DIR / "jobs"
DB_PATH = DATA_DIR / "studio.db"

# Código de acesso: só quem sabe entra. Sem ele, o app recusa iniciar em produção.
ACCESS_CODE = os.getenv("ACCESS_CODE", "")
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
TOKEN_DAYS = int(os.getenv("TOKEN_DAYS", "30"))

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "3000"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE_MB", "8")) * 1024 * 1024
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "10"))

# Escuta da fala: faster-whisper roda dentro do próprio servidor, sem custo por minuto.
WHISPER_ENABLED = _bool("WHISPER_ENABLED", True)
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "pt") or None
WHISPER_THREADS = int(os.getenv("WHISPER_THREADS", "0"))

# Olhar de diretora: Claude lê quadros da referência e escreve o plano de edição.
# Opcional. Sem chave, o estúdio usa só a análise matemática do ffmpeg.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
AI_ENABLED = _bool("AI_ENABLED", bool(ANTHROPIC_API_KEY))

# Armazenamento externo opcional (Cloudflare R2, S3, GCS em modo S3).
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "")
S3_REGION = os.getenv("S3_REGION", "auto")

RENDER_PRESET = os.getenv("RENDER_PRESET", "medium")
RENDER_CRF = os.getenv("RENDER_CRF", "20")

for d in (DATA_DIR, UPLOADS_DIR, JOBS_DIR):
    d.mkdir(parents=True, exist_ok=True)
