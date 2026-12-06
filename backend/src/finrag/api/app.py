"""Factoría y endpoints HTTP de FinRAG."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from qdrant_client import QdrantClient  # noqa: F401  # Compatibilidad con la prueba de T5.1.

from finrag import __version__
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.api.factory import build_production_deps
from finrag.contracts.api import HealthResponse
from finrag.contracts.eval import AblationRow

REPO_ROOT = Path(__file__).resolve().parents[4]


def create_app(deps: ApiDeps | None = None) -> FastAPI:
    """Crea la aplicación con dependencias inyectadas o configuración de producción."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if deps is not None:
            app.state.api_deps = deps
        else:
            app.state.api_deps, close = build_production_deps(REPO_ROOT)
            try:
                yield
            finally:
                close()
            return
        yield

    app = FastAPI(title="FinRAG API", version=__version__, lifespan=lifespan)

    @app.get("/api/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        return request.app.state.api_deps.health.check()

    @app.get("/api/eval/summary", response_model=list[AblationRow])
    def eval_summary(request: Request) -> list[AblationRow]:
        api_deps = request.app.state.api_deps
        return load_ablation_rows(api_deps.manifest_path, api_deps.reports_dir)

    return app
