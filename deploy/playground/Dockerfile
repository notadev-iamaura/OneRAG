FROM node:20-alpine AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build:warning-gate

FROM python:3.11-slim
WORKDIR /srv
COPY --from=ghcr.io/astral-sh/uv:0.8.14 /uv /usr/local/bin/uv
COPY constraints.txt ./
RUN uv pip install --system --no-cache -c constraints.txt fastapi pydantic uvicorn
COPY --from=web /web/dist/ ./frontend/dist/
COPY app/ ./app/
COPY scripts/ ./scripts/
COPY pyproject.toml REVISION ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65534
CMD ["sh", "-c", "exec python -m uvicorn scripts.public_playground:make_app --factory --host 0.0.0.0 --port ${PORT:-8080} --limit-concurrency 48 --no-access-log"]
