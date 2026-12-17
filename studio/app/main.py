"""ALL WIN STUDIO: API e interface num único serviço."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, jobs, storage, transcribe
from .media import MediaError, probe

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("studio")

app = FastAPI(title="ALL WIN STUDIO", docs_url=None, redoc_url=None)
WEB = Path(__file__).resolve().parent.parent / "web"


# ---------- acesso ----------

def _sign(payload: str) -> str:
    return hmac.new(config.SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]


def make_token() -> str:
    exp = str(int(time.time()) + config.TOKEN_DAYS * 86400)
    return f"{exp}.{_sign(exp)}"


def valid_token(token: str) -> bool:
    if not config.ACCESS_CODE:  # modo local de desenvolvimento
        return True
    exp, _, sig = (token or "").partition(".")
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(sig, _sign(exp))


def auth(request: Request):
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.query_params.get("t", "")
    if not valid_token(token):
        raise HTTPException(401, "Acesso expirado. Entre de novo com seu código.")


class Login(BaseModel):
    code: str


@app.post("/api/login")
def login(body: Login):
    if config.ACCESS_CODE and not hmac.compare_digest(body.code.strip(), config.ACCESS_CODE):
        time.sleep(1.2)
        raise HTTPException(401, "Código não reconhecido.")
    return {"token": make_token()}


@app.get("/api/health")
def health():
    return {"ok": True, "transcription": transcribe.available(), "ai": config.AI_ENABLED,
            "storage": "s3" if config.S3_BUCKET else "local"}


# ---------- envio em partes (funciona bem no 4G do iPhone) ----------

class NewUpload(BaseModel):
    filename: str
    size: int


@app.post("/api/uploads", dependencies=[Depends(auth)])
def new_upload(body: NewUpload):
    if body.size <= 0 or body.size > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Arquivos até {config.MAX_UPLOAD_MB} MB.")
    uid = uuid.uuid4().hex
    storage.upload_path(uid).touch()
    with jobs.db() as c:
        c.execute("INSERT INTO uploads (id, created, filename, size) VALUES (?,?,?,?)",
                  (uid, time.time(), body.filename[:200], body.size))
    return {"upload_id": uid, "chunk_size": config.CHUNK_SIZE}


def _upload_row(uid: str):
    with jobs.db() as c:
        row = c.execute("SELECT * FROM uploads WHERE id=?", (uid,)).fetchone()
    if not row:
        raise HTTPException(404, "Envio não encontrado.")
    return row


@app.put("/api/uploads/{uid}/{index}", dependencies=[Depends(auth)])
async def put_chunk(uid: str, index: int, request: Request):
    row = _upload_row(uid)
    if row["complete"]:
        raise HTTPException(409, "Envio já concluído.")
    offset = index * config.CHUNK_SIZE
    if offset >= row["size"]:
        raise HTTPException(400, "Parte fora do arquivo.")
    path = storage.upload_path(uid)
    written = 0
    with open(path, "r+b") as f:
        f.seek(offset)
        async for piece in request.stream():
            written += len(piece)
            if written > config.CHUNK_SIZE:
                raise HTTPException(413, "Parte maior que o combinado.")
            f.write(piece)
    with jobs.db() as c:
        c.execute("UPDATE uploads SET received = MAX(received, ?) WHERE id=?", (offset + written, uid))
    return {"ok": True, "received": offset + written}


@app.post("/api/uploads/{uid}/complete", dependencies=[Depends(auth)])
def complete_upload(uid: str):
    row = _upload_row(uid)
    path = storage.upload_path(uid)
    if path.stat().st_size != row["size"]:
        raise HTTPException(400, "O arquivo chegou incompleto. Tente enviar de novo.")
    try:
        info = probe(path)
    except MediaError:
        raise HTTPException(415, "Não consegui ler esse vídeo. Envie em MP4 ou MOV.")
    meta = info.as_dict()
    with jobs.db() as c:
        c.execute("UPDATE uploads SET complete=1, meta=? WHERE id=?", (json.dumps(meta), uid))
    return {"upload_id": uid, **meta}


# ---------- edições ----------

class NewJob(BaseModel):
    original: str
    reference: str
    instructions: str = ""


@app.post("/api/jobs", dependencies=[Depends(auth)])
def create_job(body: NewJob):
    for uid in (body.original, body.reference):
        if not _upload_row(uid)["complete"]:
            raise HTTPException(400, "Aguarde os dois envios terminarem.")
    jid = jobs.create_job(body.original, body.reference, body.instructions[:2000])
    return _public(jobs.get(jid))


@app.get("/api/jobs", dependencies=[Depends(auth)])
def list_jobs():
    return [_public(j) for j in jobs.recent()]


@app.get("/api/jobs/{jid}", dependencies=[Depends(auth)])
def get_job(jid: str):
    job = jobs.get(jid)
    if not job:
        raise HTTPException(404, "Edição não encontrada.")
    return _public(job)


@app.delete("/api/jobs/{jid}", dependencies=[Depends(auth)])
def delete_job(jid: str):
    jobs.delete(jid)
    return {"ok": True}


def _result_file(jid: str, name: str) -> Path:
    job = jobs.get(jid)
    path = storage.job_file(jid, name)
    if not job or not path.exists():
        raise HTTPException(404, "Arquivo não encontrado.")
    return path


@app.get("/api/jobs/{jid}/video", dependencies=[Depends(auth)])
def video(jid: str, download: int = 0):
    job = jobs.get(jid) or {}
    filename = (job.get("data", {}).get("result") or {}).get("filename", f"allwin-{jid}.mp4")
    path = storage.job_file(jid, "final.mp4")
    if not path.exists():
        url = storage.remote_url(jid, filename)
        if url:
            return RedirectResponse(url)
    path = _result_file(jid, "final.mp4")
    if download:
        return FileResponse(path, media_type="video/mp4", filename=filename)
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/jobs/{jid}/poster.jpg", dependencies=[Depends(auth)])
def poster(jid: str):
    return FileResponse(_result_file(jid, "poster.jpg"), media_type="image/jpeg")


@app.get("/api/jobs/{jid}/legendas.srt", dependencies=[Depends(auth)])
def srt(jid: str):
    return FileResponse(_result_file(jid, "legendas.srt"), media_type="application/x-subrip",
                        filename=f"legendas-{jid}.srt")


def _public(job: dict) -> dict:
    out = {k: job[k] for k in ("id", "created", "status", "stage", "progress", "message", "instructions")}
    out.update(job["data"])
    if job["status"] == "queued":
        out["queue_ahead"] = jobs.queue_position(job["id"])
    return out


# ---------- interface ----------

@app.middleware("http")
async def no_cache_html(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in ("/", "/index.html", "/app.js", "/styles.css"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(MediaError)
async def media_error(_, exc: MediaError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.on_event("startup")
def startup():
    if not config.ACCESS_CODE:
        if os.getenv("STUDIO_ENV", "dev") == "production":
            raise RuntimeError("Defina ACCESS_CODE antes de publicar o estúdio.")
        log.warning("ACCESS_CODE vazio: estúdio aberto, use só localmente.")
    jobs.init()
    jobs.start_worker()
    log.info("ALL WIN STUDIO pronto. Transcrição: %s. IA de visão: %s.",
             transcribe.available(), config.AI_ENABLED)


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
