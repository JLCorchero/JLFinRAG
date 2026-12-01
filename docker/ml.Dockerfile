# Contenedor de modelos (Linux CPU) para la Fase 2: torch solo-CPU y FlagEmbedding (D10).
FROM python:3.12-slim

# uv fijado a la misma versión que el host.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Primero las dependencias (capa cacheable), luego el código del proyecto.
COPY pyproject.toml uv.lock ./
COPY backend/ backend/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-groups

CMD ["uv", "run", "python", "-c", "import torch, FlagEmbedding; print(torch.__version__)"]
