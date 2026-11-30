"""Contratos de recuperación: puntuaciones por fragmento y traza completa inspeccionable."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from finrag.contracts.legal import LegalChunk, Norma

CitationId = Annotated[str, StringConstraints(pattern=r"^C\d{1,2}$")]


class RetrievalMode(StrEnum):
    """Las tres configuraciones del Ablation Study (AGENTS.md §1.5)."""

    DENSE = "dense"
    HYBRID = "hybrid"  # denso + disperso fusionados con RRF
    HYBRID_RERANK = "hybrid_rerank"  # + reranker cross-encoder y gate tau


class QueryFilters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    normas: list[Norma] = Field(default_factory=list)
    articulo: str | None = None


class RetrievedChunk(BaseModel):
    """Fragmento devuelto por la recuperación, con la puntuación de cada etapa."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_id: CitationId = Field(description="Id corto que ve el LLM, p. ej. 'C1'.")
    chunk: LegalChunk
    dense_score: float | None = None
    dense_rank: int | None = Field(default=None, ge=1)
    sparse_score: float | None = None
    sparse_rank: int | None = Field(default=None, ge=1)
    rrf_score: float | None = None
    rrf_rank: int | None = Field(default=None, ge=1)
    rerank_score: float | None = Field(default=None, description="Normalizado con sigmoide [0,1].")
    final_rank: int = Field(ge=1)

    @model_validator(mode="after")
    def _check_scores(self) -> Self:
        if self.dense_score is None and self.sparse_score is None:
            raise ValueError("un fragmento recuperado necesita puntuación densa o dispersa")
        if self.rerank_score is not None and not 0.0 <= self.rerank_score <= 1.0:
            raise ValueError("rerank_score debe estar normalizado en [0, 1]")
        return self


class StageLatencies(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    embed_ms: float = Field(ge=0)
    search_ms: float = Field(ge=0)
    rerank_ms: float | None = Field(default=None, ge=0)


class RetrievalTrace(BaseModel):
    """Todo lo necesario para explicar *por qué* se usaron (o no) estos fragmentos."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]
    mode: RetrievalMode
    filters: QueryFilters = Field(default_factory=QueryFilters)
    embedding_model: str
    reranker_model: str | None = None
    top_k_candidates: int = Field(default=20, ge=1)
    top_k_final: int = Field(default=5, ge=1)
    candidates: list[RetrievedChunk] = Field(description="Resultados de etapa 1 (RRF o denso).")
    final: list[RetrievedChunk] = Field(description="Fragmentos que se pasan al LLM.")
    tau: float | None = Field(default=None, ge=0.0, le=1.0)
    max_rerank_score: float | None = Field(default=None, ge=0.0, le=1.0)
    gate_passed: bool
    latencies: StageLatencies

    @model_validator(mode="after")
    def _check_gate(self) -> Self:
        if len(self.final) > self.top_k_final:
            raise ValueError("final tiene más fragmentos que top_k_final")
        ids = [c.citation_id for c in self.final]
        if len(ids) != len(set(ids)):
            raise ValueError("los citation_id deben ser únicos dentro de final")
        if self.mode is RetrievalMode.HYBRID_RERANK:
            if self.tau is None or self.reranker_model is None:
                raise ValueError("hybrid_rerank requiere tau y reranker_model")
            if self.final and self.max_rerank_score is None:
                raise ValueError("hybrid_rerank con resultados requiere max_rerank_score")
            expected = self.max_rerank_score is not None and self.max_rerank_score >= self.tau
            if self.gate_passed != expected:
                raise ValueError("gate_passed debe ser igual a max_rerank_score >= tau")
        return self

    def by_citation_id(self) -> dict[str, RetrievedChunk]:
        return {c.citation_id: c for c in self.final}
