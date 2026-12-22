FROM python:3.11-slim

# ffmpeg is required by faster-whisper / audio loading.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Run as a non-root user.
RUN useradd --create-home --shell /bin/bash appuser
WORKDIR /app

# Layer-caching: dependencies first, code last.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

# Writable data dir for SQLite (calls DB) — app writes here at runtime.
RUN mkdir -p /app/data && chown -R appuser /app/data

USER appuser
ENV GRADIO_SERVER_NAME=0.0.0.0 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 7860
CMD ["python", "src/ui/app.py"]
