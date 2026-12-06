"""Factoría y endpoints HTTP de FinRAG."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from qdrant_client import QdrantClient

from finrag import __version__
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.contracts.api import HealthResponse
from finrag.contracts.eval import AblationRow


def create_app(deps: ApiDeps | None = None) -> FastAPI:
    """Crea la aplicación con dependencias inyectadas o configuración de producción."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.api_deps = deps
        if deps is None:
            app.state.qdrant_client_factory = QdrantClient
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
