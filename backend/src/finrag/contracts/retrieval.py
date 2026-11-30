"""Contratos de recuperación: puntuaciones por fragmento y traza completa inspeccionable."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from finrag.contracts.legal import LegalChunk, NonEmptyStr, Norma, OptionalStr

CitationId = Annotated[str, StringConstraints(pattern=r"^C[1-9]\d?$")]


class RetrievalMode(StrEnum):
    """Las tres configuraciones del Ablation Study (AGENTS.md §1.5)."""

    DENSE = "dense"
    HYBRID = "hybrid"  # denso + disperso fusionados con RRF
    HYBRID_RERANK = "hybrid_rerank"  # + reranker cross-encoder y gate tau


class QueryFilters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    normas: list[Norma] = Field(default_factory=list)
    articulo: OptionalStr = None


class RetrievedChunk(BaseModel):
    """Fragmento devuelto por la recuperación, con la puntuación de cada etapa."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_id: CitationId = Field(description="Id corto que ve el LLM, p. ej. 'C1'.")
    chunk: LegalChunk
    dense_score: float | None = Field(default=None, allow_inf_nan=False)
    dense_rank: int | None = Field(default=None, ge=1)
    sparse_score: float | None = Field(default=None, allow_inf_nan=False)
    sparse_rank: int | None = Field(default=None, ge=1)
    rrf_score: float | None = Field(default=None, allow_inf_nan=False)
    rrf_rank: int | None = Field(default=None, ge=1)
    rerank_score: float | None = Field(
        default=None, allow_inf_nan=False, description="Normalizado con sigmoide [0,1]."
    )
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

    embed_ms: float = Field(ge=0, allow_inf_nan=False)
    search_ms: float = Field(ge=0, allow_inf_nan=False)
    rerank_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class RetrievalTrace(BaseModel):
    """Todo lo necesario para explicar *por qué* se usaron (o no) estos fragmentos."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: NonEmptyStr
    mode: RetrievalMode
    filters: QueryFilters = Field(default_factory=QueryFilters)
    embedding_model: NonEmptyStr
    reranker_model: OptionalStr = None
    top_k_candidates: int = Field(default=20, ge=1)
    top_k_final: int = Field(default=5, ge=1)
    candidates: list[RetrievedChunk] = Field(description="Resultados de etapa 1 (RRF o denso).")
    final: list[RetrievedChunk] = Field(description="Fragmentos que se pasan al LLM.")
    tau: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    max_rerank_score: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    gate_passed: bool
    latencies: StageLatencies

    @model_validator(mode="after")
    def _check_gate(self) -> Self:
        if self.top_k_final > self.top_k_candidates:
            raise ValueError("top_k_final debe ser <= top_k_candidates")
        if len(self.candidates) > self.top_k_candidates:
            raise ValueError("candidates tiene más fragmentos que top_k_candidates")
        if len(self.final) > self.top_k_final:
            raise ValueError("final tiene más fragmentos que top_k_final")
        ids = [c.citation_id for c in self.final]
        if len(ids) != len(set(ids)):
            raise ValueError("los citation_id deben ser únicos dentro de final")
        final_chunk_ids = [c.chunk.chunk_id for c in self.final]
        if len(final_chunk_ids) != len(set(final_chunk_ids)):
            raise ValueError("los chunk_id deben ser únicos dentro de final")
        candidate_chunk_ids = {c.chunk.chunk_id for c in self.candidates}
        if not set(final_chunk_ids) <= candidate_chunk_ids:
            raise ValueError("todo fragmento de final debe estar presente en candidates")

        if self.mode is RetrievalMode.HYBRID_RERANK:
            if self.tau is None or self.reranker_model is None:
                raise ValueError("hybrid_rerank requiere tau y reranker_model")
            if self.latencies.rerank_ms is None:
                raise ValueError("hybrid_rerank requiere latencies.rerank_ms")
            if any(c.rerank_score is None for c in self.final):
                raise ValueError("todos los fragmentos de final deben tener rerank_score")
            if self.final:
                if self.max_rerank_score is None:
                    raise ValueError("hybrid_rerank con resultados requiere max_rerank_score")
                computed_max = max(c.rerank_score for c in self.final if c.rerank_score is not None)
                if not math.isclose(self.max_rerank_score, computed_max, rel_tol=0.0, abs_tol=1e-9):
                    raise ValueError(
                        "max_rerank_score debe coincidir con el máximo rerank_score de final"
                    )
            elif self.max_rerank_score is not None:
                raise ValueError("hybrid_rerank sin resultados requiere max_rerank_score=None")
            expected = self.max_rerank_score is not None and self.max_rerank_score >= self.tau
            if self.gate_passed != expected:
                raise ValueError("gate_passed debe ser igual a max_rerank_score >= tau")
        else:
            if (
                self.tau is not None
                or self.reranker_model is not None
                or self.max_rerank_score is not None
            ):
                raise ValueError(
                    "los modos dense e hybrid no admiten tau, reranker_model ni max_rerank_score"
                )
            if self.gate_passed != bool(self.final):
                raise ValueError("en dense e hybrid gate_passed debe coincidir con bool(final)")
        return self

    def by_citation_id(self) -> dict[str, RetrievedChunk]:
        return {c.citation_id: c for c in self.final}
