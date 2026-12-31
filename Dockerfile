# One image for the whole product: API + dashboard, live workers and the agent.
# Build:  docker build -t novaflow .

# 1. Build the React dashboard
FROM node:20-alpine AS dashboard
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. Python app
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FASTEMBED_CACHE_PATH=/app/.cache/fastembed
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt
# download the embedding model once, at build time, not on the first search
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"
COPY . .
COPY --from=dashboard /web/dist frontend/dist
# reports from the repo, copied into the reports volume when the API starts (see compose.yml)
RUN cp -r reports reports_seed
RUN useradd --create-home app && mkdir -p data/raw data/uploads reports/audit && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=4)"
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
