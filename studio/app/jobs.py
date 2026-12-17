"""Fila de edições guardada em SQLite, com um trabalhador dedicado."""
from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from . import config

log = logging.getLogger("studio.jobs")
_db_lock = threading.Lock()
_wake = threading.Event()

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  created REAL NOT NULL,
  updated REAL NOT NULL,
  status TEXT NOT NULL,          -- queued | running | done | error
  stage TEXT NOT NULL DEFAULT '',
  progress REAL NOT NULL DEFAULT 0,
  message TEXT NOT NULL DEFAULT '',
  original TEXT NOT NULL,
  reference TEXT NOT NULL,
  instructions TEXT NOT NULL DEFAULT '',
  data TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS uploads (
  id TEXT PRIMARY KEY,
  created REAL NOT NULL,
  filename TEXT NOT NULL,
  size INTEGER NOT NULL,
  received INTEGER NOT NULL DEFAULT 0,
  complete INTEGER NOT NULL DEFAULT 0,
  meta TEXT NOT NULL DEFAULT '{}'
);
"""


@contextmanager
def db():
    with _db_lock:
        conn = sqlite3.connect(config.DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def init():
    with db() as c:
        c.executescript(SCHEMA)
        # Trabalhos interrompidos por reinício voltam para a fila.
        c.execute("UPDATE jobs SET status='queued', stage='Na fila', progress=0 WHERE status='running'")


def create_job(original: str, reference: str, instructions: str) -> str:
    jid = uuid.uuid4().hex[:12]
    now = time.time()
    with db() as c:
        c.execute("INSERT INTO jobs (id, created, updated, status, stage, original, reference, instructions)"
                  " VALUES (?,?,?,?,?,?,?,?)",
                  (jid, now, now, "queued", "Na fila", original, reference, instructions))
    _wake.set()
    return jid


def update(jid: str, **fields):
    data = fields.pop("data", None)
    fields["updated"] = time.time()
    with db() as c:
        if data is not None:
            row = c.execute("SELECT data FROM jobs WHERE id=?", (jid,)).fetchone()
            merged = json.loads(row["data"]) if row else {}
            merged.update(data)
            fields["data"] = json.dumps(merged, ensure_ascii=False)
        cols = ", ".join(f"{k}=?" for k in fields)
        c.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), jid))


def get(jid: str) -> dict | None:
    with db() as c:
        row = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    return _row(row) if row else None


def recent(limit: int = 20) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    return [_row(r) for r in rows]


def queue_position(jid: str) -> int:
    with db() as c:
        row = c.execute("SELECT created FROM jobs WHERE id=?", (jid,)).fetchone()
        if not row:
            return 0
        n = c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running') AND created < ?",
                      (row["created"],)).fetchone()[0]
    return n


def delete(jid: str):
    with db() as c:
        c.execute("DELETE FROM jobs WHERE id=?", (jid,))
    shutil.rmtree(config.JOBS_DIR / jid, ignore_errors=True)


def _row(row) -> dict:
    d = dict(row)
    d["data"] = json.loads(d.get("data") or "{}")
    return d


def _next_job() -> dict | None:
    with db() as c:
        row = c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if row:
            c.execute("UPDATE jobs SET status='running', updated=? WHERE id=?", (time.time(), row["id"]))
    return _row(row) if row else None


def _cleanup():
    """Apaga vídeos antigos para o disco não encher (prazo em RETENTION_DAYS)."""
    limit = time.time() - config.RETENTION_DAYS * 86400
    with db() as c:
        old_jobs = [r["id"] for r in c.execute("SELECT id FROM jobs WHERE created < ?", (limit,))]
        old_up = [r["id"] for r in c.execute("SELECT id FROM uploads WHERE created < ?", (limit,))]
        c.execute("DELETE FROM jobs WHERE created < ?", (limit,))
        c.execute("DELETE FROM uploads WHERE created < ?", (limit,))
    for jid in old_jobs:
        shutil.rmtree(config.JOBS_DIR / jid, ignore_errors=True)
    for uid in old_up:
        for f in config.UPLOADS_DIR.glob(f"{uid}*"):
            f.unlink(missing_ok=True)


def worker_loop():
    from .pipeline import process  # import tardio para evitar ciclo
    last_cleanup = 0.0
    while True:
        if time.time() - last_cleanup > 3600:
            try:
                _cleanup()
            except Exception:  # limpeza nunca derruba o trabalhador
                log.exception("falha na limpeza")
            last_cleanup = time.time()
        job = _next_job()
        if not job:
            _wake.wait(timeout=30)
            _wake.clear()
            continue
        try:
            process(job)
        except Exception as exc:
            log.exception("edição %s falhou", job["id"])
            update(job["id"], status="error", stage="Algo travou no caminho",
                   message=str(exc)[:800])


def start_worker():
    t = threading.Thread(target=worker_loop, name="studio-worker", daemon=True)
    t.start()
    return t
