# syntax=docker/dockerfile:1

FROM node:26-bookworm-slim AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS app

ARG BAKE_MODELS=0

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    HOME=/home/user \
    HF_HOME=/home/user/.cache/huggingface \
    ONNX_CACHE_DIR=/home/user/.cache/onnx \
    RERANKER_REVISION=953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e \
    FINRAG_FRONTEND_DIR=/app/frontend/dist \
    HF_HUB_OFFLINE=${BAKE_MODELS}

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY backend/src/ backend/src/
COPY backend/README.md backend/README.md
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    UV_CACHE_DIR=/root/.cache/uv uv sync --frozen --no-dev --no-group eval

COPY docs/corpus/catalog.yaml docs/corpus/catalog.yaml
COPY eval/config/ eval/config/

# Solo informes JSON FINAL a los que apunta ablation_manifest.yaml; se omiten
# borradores de calibración, Markdown y resultados no publicados.
COPY eval/reports/test_dense_max_20261203T201347Z_687106.json eval/reports/
COPY eval/reports/test_hybrid_max_20261203T201440Z_920565.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261203T201706Z_46c1f5.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261203T203742Z_2922ed.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261203T205425Z_69b30b.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261203T205713Z_688398.json eval/reports/
COPY eval/reports/test_dense_max_20261205T150030Z_24af7f.json eval/reports/
COPY eval/reports/test_hybrid_max_20261206T202138Z_a7dfd4.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261203T221515Z_84690d.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261204T065709Z_1614ae.json eval/reports/
COPY eval/reports/test_hybrid_rerank_max_20261205T135515Z_a9c427.json eval/reports/

COPY --from=frontend-build /frontend/dist/ /app/frontend/dist/

RUN useradd -m -u 1000 user \
    && mkdir -p /home/user/.cache/huggingface /home/user/.cache/onnx \
    && chown -R user:user /app /home/user

USER 1000:1000

# Reranker: se copia el ONNX INT8 ya exportado y calibrado (mismo sha256 con el que se fijó τ).
# El script de despliegue lo deja en docker/models/onnx/; en local el directorio solo tiene .gitkeep
# y el servicio app del compose monta data/models/onnx. Exportarlo en el build no cabe en 8 GB.
COPY --chown=1000:1000 docker/models/onnx/ /home/user/.cache/onnx/

# En el Space (repo limitado a 1 GB) el ONNX no viaja en el contexto: el script de despliegue fija
# ONNX_REPO y ONNX_REVISION y se descarga del repo de modelo público, verificando el sha256 calibrado.
ARG ONNX_REPO=""
ARG ONNX_REVISION=""
ARG ONNX_SHA256=00b83a14874007d49c92dab3c42ec9fffd7ffa11e0a1e822ba562485bee50159
RUN if [ -n "$ONNX_REPO" ]; then \
    HF_HUB_OFFLINE=0 python -c 'import os; from huggingface_hub import hf_hub_download; [hf_hub_download(os.environ["ONNX_REPO"], f, revision=os.environ["ONNX_REVISION"], local_dir="/home/user/.cache/onnx/bge-reranker-v2-m3-int8") for f in ("model_quantized.onnx", "metadata.json")]' \
    && echo "$ONNX_SHA256  /home/user/.cache/onnx/bge-reranker-v2-m3-int8/model_quantized.onnx" | sha256sum -c - \
    && rm -rf /home/user/.cache/onnx/bge-reranker-v2-m3-int8/.cache; \
    fi

# Con BAKE_MODELS=1: tokenizador y configuración del reranker (revisión de τ; el ONNX ya está copiado)
# y bge-m3; se descarga el snapshot completo sin cargarlo en memoria (huggingface_hub
# rechaza en modo offline un snapshot incompleto, así que no se filtran ficheros).
RUN if [ "$BAKE_MODELS" = "1" ]; then \
    HF_HUB_OFFLINE=0 python -c 'from huggingface_hub import snapshot_download; from finrag.retrieval.config import RetrievalSettings; snapshot_download(RetrievalSettings().embedding_model)' \
    && HF_HUB_OFFLINE=0 python -c 'import os; from huggingface_hub import snapshot_download; from finrag.retrieval.config import RetrievalSettings; s = RetrievalSettings(); snapshot_download(s.reranker_model, revision=os.environ["RERANKER_REVISION"], allow_patterns=["*.json", "*.model", "*.txt"])' \
    && test -f /home/user/.cache/onnx/bge-reranker-v2-m3-int8/model_quantized.onnx; \
    fi

EXPOSE 7860

# Sin access log de uvicorn: registraría la IP del cliente (privacidad, ADR-005).
CMD ["sh", "-c", "exec uvicorn --factory finrag.api.app:create_app --host 0.0.0.0 --port ${PORT:-7860} --workers 1 --no-access-log"]
