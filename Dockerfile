FROM python:3.11-slim

# ffmpeg is required by faster-whisper / audio loading.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Run as a non-root user.
RUN useradd --create-home --shell /bin/bash appuser
WORKDIR /app

# Layer-caching: dependencies first, code last. Runtime dependencies only (no test tools).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
# The 100 demo calls (audio + manifest). Read-only, so it lives outside the writable data volume.
COPY samples/ ./samples/

# Writable dirs: SQLite calls DB and reports (data), and the downloaded Whisper model (cache).
RUN mkdir -p /app/data /app/cache/huggingface \
    && chown -R appuser /app/data /app/cache

USER appuser
ENV GRADIO_SERVER_NAME=0.0.0.0 \
    HF_HOME=/app/cache/huggingface \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 7860

# Healthy when the web UI answers.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7860/', timeout=4).status == 200 else 1)"

CMD ["python", "src/ui/app.py"]
