FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN --mount=type=secret,id=ca_bundle,target=/etc/ssl/certs/ca-certificates.crt \
    NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS models
WORKDIR /app
COPY scripts/fetch_models.py scripts/fetch_models.py
RUN --mount=type=secret,id=ca_bundle,target=/etc/ssl/certs/ca-certificates.crt \
    python scripts/fetch_models.py

FROM python:3.12-slim AS runtime
ENV CITEFLOW_LIBRARY=bundled PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 \
    CITEFLOW_MODELS=/app/models UV_PROJECT_ENVIRONMENT=/app/.venv PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN --mount=type=secret,id=ca_bundle,target=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir uv==0.13.9
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=ca_bundle,target=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt uv sync --locked --no-dev --no-install-project --no-cache
COPY src ./src
COPY README.md ./
RUN --mount=type=secret,id=ca_bundle,target=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt uv sync --locked --no-dev --no-editable --no-cache
COPY evaluation ./evaluation
COPY --from=models /app/models ./models
COPY --from=web /web/dist ./frontend/dist
RUN chmod -R a+rX evaluation frontend/dist && useradd --create-home --uid 1000 citeflow
USER citeflow
EXPOSE 7860
CMD ["uvicorn", "citeflow.api:app", "--host", "0.0.0.0", "--port", "7860"]
