"""Factoría y endpoints HTTP de FinRAG."""

from __future__ import annotations

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from opentelemetry.trace import TracerProvider
from qdrant_client import QdrantClient  # noqa: F401  # Compatibilidad con la prueba de T5.1.

from finrag import __version__
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.api.factory import build_production_deps
from finrag.api.telemetry import build_tracer_provider  # noqa: F401
from finrag.contracts.api import HealthResponse, QueryRequest
from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import FinRAGResponse

REPO_ROOT = Path(__file__).resolve().parents[4]
logger = logging.getLogger(__name__)
_QUERY_SERVICE_UNAVAILABLE = "Servicio de recuperación no disponible temporalmente"


def create_app(
    deps: ApiDeps | None = None,
    *,
    tracer_provider: TracerProvider | None = None,
) -> FastAPI:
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
    app.state.query_lock = threading.Lock()

    @app.get("/api/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        return request.app.state.api_deps.health.check()

    @app.get("/api/eval/summary", response_model=list[AblationRow])
    def eval_summary(request: Request) -> list[AblationRow]:
        api_deps = request.app.state.api_deps
        return load_ablation_rows(api_deps.manifest_path, api_deps.reports_dir)

    @app.post(
        "/api/query",
        response_model=FinRAGResponse,
        responses={
            503: {
                "description": "Servicio de recuperación no disponible temporalmente",
                "content": {
                    "application/json": {"example": {"detail": _QUERY_SERVICE_UNAVAILABLE}}
                },
            }
        },
    )
    def query(body: QueryRequest, request: Request) -> FinRAGResponse:
        """Ejecuta una consulta normativa, serializada para proteger los modelos locales."""
        with request.app.state.query_lock:
            try:
                return request.app.state.api_deps.engine.answer(body)
            except Exception as exc:
                request_id = getattr(request.state, "request_id", None)
                logger.exception(
                    "Fallo del motor de consulta (%s; request_id=%s)",
                    type(exc).__name__,
                    request_id,
                    exc_info=False,
                )
                raise HTTPException(
                    status_code=503,
                    detail=_QUERY_SERVICE_UNAVAILABLE,
                ) from None

    return app
