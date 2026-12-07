"""Factoría y endpoints HTTP de FinRAG."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from opentelemetry.trace import TracerProvider
from qdrant_client import QdrantClient  # noqa: F401  # Compatibilidad con la prueba de T5.1.

from finrag import __version__
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.api.factory import build_production_deps
from finrag.api.rate_limit import client_ip
from finrag.api.telemetry import build_tracer_provider
from finrag.contracts.api import HealthResponse, QueryRequest, RateLimitedResponse
from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import FinRAGResponse

REPO_ROOT = Path(__file__).resolve().parents[4]
logger = logging.getLogger(__name__)
_QUERY_SERVICE_UNAVAILABLE = "Servicio de recuperación no disponible temporalmente"
_RATE_LIMIT_DETAIL = (
    "Has alcanzado el límite de consultas de la demo. Inténtalo de nuevo en unos segundos."
)


def create_app(
    deps: ApiDeps | None = None,
    *,
    tracer_provider: TracerProvider | None = None,
    frontend_dir: Path | None = None,
) -> FastAPI:
    """Crea la aplicación con dependencias inyectadas o configuración de producción."""
    owns_provider = deps is None and tracer_provider is None
    app_tracer_provider = build_tracer_provider() if owns_provider else tracer_provider

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        close = None
        try:
            if deps is not None:
                app.state.api_deps = deps
            else:
                app.state.api_deps, close = build_production_deps(
                    REPO_ROOT,
                    tracer_provider=app_tracer_provider,
                )
            yield
        finally:
            try:
                if close is not None:
                    close()
            finally:
                if owns_provider and app_tracer_provider is not None:
                    app_tracer_provider.shutdown()

    if app_tracer_provider is not None:
        telemetry = {
            "tracer_provider": app_tracer_provider,
            "metrics": False,
            "logs": False,
        }
    else:
        telemetry = {"tracing": False, "metrics": False, "logs": False}

    app = FastAPI(
        title="FinRAG API",
        version=__version__,
        lifespan=lifespan,
        telemetry=telemetry,
    )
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
            429: {
                "model": RateLimitedResponse,
                "description": "Se ha alcanzado el límite de consultas de la demo.",
            },
            503: {
                "description": "Servicio de recuperación no disponible temporalmente",
                "content": {
                    "application/json": {"example": {"detail": _QUERY_SERVICE_UNAVAILABLE}}
                },
            },
        },
    )
    def query(body: QueryRequest, request: Request) -> FinRAGResponse | JSONResponse:
        """Ejecuta una consulta normativa, serializada para proteger los modelos locales."""
        api_deps = request.app.state.api_deps
        if api_deps.rate_limiter is not None:
            decision = api_deps.rate_limiter.check(client_ip(request, api_deps.trusted_proxies))
            if not decision.allowed:
                logger.warning("Consulta rechazada por límite.")
                limited_response = RateLimitedResponse(
                    detail=_RATE_LIMIT_DETAIL,
                    retry_after_s=decision.retry_after_s,
                )
                return JSONResponse(
                    status_code=429,
                    content=limited_response.model_dump(),
                    headers={"Retry-After": str(decision.retry_after_s)},
                )

        with request.app.state.query_lock:
            try:
                return api_deps.engine.answer(body)
            except Exception as exc:
                # Solo el tipo de excepción: ni la consulta ni el mensaje (pueden llevar datos).
                logger.error("Fallo del motor de consulta (%s).", type(exc).__name__)
                raise HTTPException(
                    status_code=503,
                    detail=_QUERY_SERVICE_UNAVAILABLE,
                ) from None

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "HEAD"],
        include_in_schema=False,
    )
    def unknown_api_path(path: str) -> JSONResponse:
        """Impide que rutas API desconocidas reciban el fallback HTML del frontend."""
        del path
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    resolved_frontend_dir = _resolve_frontend_dir(deps, frontend_dir)
    if resolved_frontend_dir is not None:
        app.frontend("/", directory=str(resolved_frontend_dir))

    return app


def _resolve_frontend_dir(
    deps: ApiDeps | None,
    frontend_dir: Path | None,
) -> Path | None:
    """Resuelve el build estático explícito o el configurado en producción."""
    if frontend_dir is None:
        if deps is not None:
            return None
        configured_dir = os.getenv("FINRAG_FRONTEND_DIR", "").strip()
        if not configured_dir:
            return None
        candidate = Path(configured_dir)
    else:
        candidate = frontend_dir

    if not candidate.is_dir() or not (candidate / "index.html").is_file():
        logger.info("No se sirve frontend: falta index.html en %s", candidate)
        return None
    return candidate
