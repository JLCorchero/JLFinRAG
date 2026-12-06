"""Factoría y endpoints HTTP de FinRAG."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from qdrant_client import QdrantClient

from finrag import __version__
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.api.health import QdrantHealthProbe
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
            from finrag.generation.config import GenerationSettings
            from finrag.retrieval.config import RetrievalSettings

            retrieval_settings = RetrievalSettings()
            generation_settings = GenerationSettings()
            client = QdrantClient(
                url=retrieval_settings.qdrant_url,
                api_key=retrieval_settings.qdrant_api_key,
                timeout=retrieval_settings.qdrant_timeout_s,
            )
            app.state.api_deps = ApiDeps(
                health=QdrantHealthProbe(
                    client=client,
                    collection_alias=retrieval_settings.qdrant_collection_alias,
                    retrieval_settings=retrieval_settings,
                    generation_settings=generation_settings,
                ),
                manifest_path=REPO_ROOT / "eval/config/ablation_manifest.yaml",
                reports_dir=REPO_ROOT / "eval/reports",
            )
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
