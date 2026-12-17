"""Onde os vídeos moram: disco do servidor e, se configurado, um bucket S3/R2."""
from __future__ import annotations

import logging
from pathlib import Path

from . import config

log = logging.getLogger("studio.storage")


def upload_path(upload_id: str) -> Path:
    return config.UPLOADS_DIR / f"{upload_id}.bin"


def job_file(jid: str, name: str) -> Path:
    return config.JOBS_DIR / jid / name


def _s3():
    if not config.S3_BUCKET:
        return None
    import boto3
    return boto3.client("s3", endpoint_url=config.S3_ENDPOINT or None, region_name=config.S3_REGION)


def publish(jid: str, final: Path):
    """Copia o resultado para o bucket, quando houver. O disco local segue como cache."""
    client = _s3()
    if client is None:
        return
    client.upload_file(str(final), config.S3_BUCKET, f"results/{jid}.mp4",
                       ExtraArgs={"ContentType": "video/mp4"})


def remote_url(jid: str, filename: str) -> str | None:
    client = _s3()
    if client is None:
        return None
    return client.generate_presigned_url(
        "get_object", ExpiresIn=3600,
        Params={"Bucket": config.S3_BUCKET, "Key": f"results/{jid}.mp4",
                "ResponseContentDisposition": f'attachment; filename="{filename}"'})
