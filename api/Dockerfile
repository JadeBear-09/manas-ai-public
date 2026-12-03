# Build from the repository root: docker build -f api/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MANAS_CONTENT_DIR=/app/content

WORKDIR /app/api
COPY api/pyproject.toml ./
COPY api/src ./src
RUN pip install --no-cache-dir ".[postgres]"
COPY content /app/content

RUN useradd --create-home manas
USER manas
EXPOSE 8000
# Hosts such as Render set PORT; docker-compose and local runs use 8000.
HEALTHCHECK CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\", \"8000\")}/api/health')"
CMD ["sh", "-c", "exec uvicorn manas_ai.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
