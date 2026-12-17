# ALL WIN STUDIO: um único container com interface, API, fila e renderização.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg python3 python3-venv ca-certificates \
      fonts-montserrat fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
RUN python3 -m venv /venv
ENV PATH=/venv/bin:$PATH
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Baixa o modelo de escuta durante o build, para a primeira edição não esperar.
ARG WHISPER_MODEL=small
ARG PRELOAD_MODEL=1
ENV WHISPER_MODEL=${WHISPER_MODEL} HF_HOME=/srv/models
RUN mkdir -p /srv/models
RUN if [ "$PRELOAD_MODEL" = "1" ]; then python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', device='cpu', compute_type='int8')"; fi

COPY app ./app
COPY web ./web

# Roda com o usuário 1000 (exigência do Hugging Face Spaces e boa prática em qualquer nuvem).
RUN mkdir -p /data && chown -R 1000:1000 /data /srv/models
USER 1000
ENV DATA_DIR=/data STUDIO_ENV=production PORT=8080 HOME=/tmp
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
