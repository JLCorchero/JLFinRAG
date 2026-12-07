"""Contratos HTTP públicos de la API FastAPI (peticiones y estado del servicio)."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from finrag.contracts.legal import NonEmptyStr, OptionalStr
from finrag.contracts.retrieval import QueryFilters, RetrievalMode


class QueryRequest(BaseModel):
    """Petición de consulta normativa para ``POST /api/query``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: Annotated[NonEmptyStr, Field(max_length=2000)]
    filters: QueryFilters = Field(default_factory=QueryFilters)
    mode: RetrievalMode = RetrievalMode.HYBRID_RERANK


class RateLimitedResponse(BaseModel):
    """Respuesta estructurada cuando se agota el límite de consultas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    detail: NonEmptyStr
    retry_after_s: int = Field(ge=1)


class HealthResponse(BaseModel):
    """Estado de salud del servicio y dependencias para ``GET /api/health``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok", "degraded"]
    version: NonEmptyStr
    qdrant_ok: bool
    collection_points: int | None = Field(default=None, ge=0)
    embedding_model: NonEmptyStr
    reranker_model: NonEmptyStr
    llm_primary: NonEmptyStr
    llm_active_provider: OptionalStr = None

    @model_validator(mode="after")
    def _check_status_vs_qdrant(self) -> Self:
        if not self.qdrant_ok and self.collection_points is not None:
            raise ValueError("si qdrant_ok es False, collection_points debe ser None")
        if self.status == "ok":
            if not self.qdrant_ok:
                raise ValueError("status='ok' requiere qdrant_ok=True")
            if self.collection_points is None or self.collection_points <= 0:
                raise ValueError("status='ok' requiere collection_points > 0")
            if self.llm_active_provider is None:
                raise ValueError("status='ok' requiere llm_active_provider activo")
        return self
