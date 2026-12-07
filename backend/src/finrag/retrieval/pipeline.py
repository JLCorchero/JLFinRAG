"""Pipeline completo de recuperación (etapa 1 + reranker + gate τ) — T2.7."""

from __future__ import annotations

import math
import time
from pathlib import Path

from opentelemetry.trace import NoOpTracerProvider, TracerProvider

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import (
    QueryFilters,
    RetrievalMode,
    RetrievalTrace,
    RetrievedChunk,
    StageLatencies,
)
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.reranker import Reranker
from finrag.retrieval.scope import DEFAULT_CATALOG_PATH, format_embedding_text, load_catalog_titles
from finrag.retrieval.search import HybridSearcher, StageOneHit

_EMPTY_FILTERS = QueryFilters()


def _to_retrieved_chunk(
    hit: StageOneHit,
    *,
    citation_id: str,
    final_rank: int,
    rerank_score: float | None,
) -> RetrievedChunk:
    return RetrievedChunk(
        citation_id=citation_id,
        chunk=hit.chunk,
        dense_score=hit.dense_score,
        dense_rank=hit.dense_rank,
        sparse_score=hit.sparse_score,
        sparse_rank=hit.sparse_rank,
        rrf_score=hit.rrf_score,
        rrf_rank=hit.rrf_rank,
        rerank_score=rerank_score,
        final_rank=final_rank,
    )


class Retriever:
    """Orquesta la etapa 1 (``HybridSearcher``), el reranker y el gate ``tau``."""

    def __init__(
        self,
        searcher: HybridSearcher,
        reranker: Reranker | None,
        settings: RetrievalSettings,
        *,
        catalog_path: Path = DEFAULT_CATALOG_PATH,
        tracer_provider: TracerProvider | None = None,
    ) -> None:
        self._searcher = searcher
        self._reranker = reranker
        self._settings = settings
        self._catalog_path = catalog_path
        provider = tracer_provider if tracer_provider is not None else NoOpTracerProvider()
        self._tracer = provider.get_tracer("finrag")
        self._catalog_titles: dict[Norma, str] | None = None

    def retrieve(
        self,
        query: str,
        filters: QueryFilters = _EMPTY_FILTERS,
        mode: RetrievalMode = RetrievalMode.HYBRID_RERANK,
        tau: float | None = None,
    ) -> RetrievalTrace:
        """Ejecuta la recuperación y devuelve un ``RetrievalTrace`` validado por contrato."""
        query_clean = query.strip()
        if not query_clean:
            raise ValueError("La consulta no puede estar vacía")

        effective_tau: float | None = None
        if mode is RetrievalMode.HYBRID_RERANK:
            if self._reranker is None:
                raise ValueError("El modo hybrid_rerank requiere un reranker configurado")
            effective_tau = self._settings.rerank_tau if tau is None else tau
            if effective_tau is None:
                raise ValueError(
                    "El modo hybrid_rerank requiere un umbral tau explícito o en settings"
                )
            if not math.isfinite(effective_tau) or not (0.0 <= effective_tau <= 1.0):
                raise ValueError("El umbral tau debe estar en el rango [0, 1]")

        with self._tracer.start_as_current_span(
            "stage.retrieval",
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            span.set_attribute("retrieval.mode", mode.value)
            stage1 = self._searcher.search(query_clean, filters, mode)
            span.set_attribute("retrieval.candidates", len(stage1.hits))

        if not stage1.hits:
            rerank_ms = 0.0 if mode is RetrievalMode.HYBRID_RERANK else None
            reranker_model = (
                self._reranker.model_name
                if mode is RetrievalMode.HYBRID_RERANK and self._reranker is not None
                else None
            )
            return RetrievalTrace(
                query=query_clean,
                mode=mode,
                filters=filters,
                embedding_model=self._searcher.embedding_model,
                reranker_model=reranker_model,
                top_k_candidates=self._settings.top_k_candidates,
                top_k_final=self._settings.top_k_final,
                candidates=[],
                final=[],
                tau=effective_tau,
                max_rerank_score=None,
                gate_passed=False,
                latencies=StageLatencies(
                    embed_ms=stage1.embed_ms,
                    search_ms=stage1.search_ms,
                    rerank_ms=rerank_ms,
                ),
            )

        if mode is not RetrievalMode.HYBRID_RERANK:
            candidates = [
                _to_retrieved_chunk(
                    hit,
                    citation_id=f"C{hit.stage1_rank}",
                    final_rank=hit.stage1_rank,
                    rerank_score=None,
                )
                for hit in stage1.hits
            ]
            final = candidates[: self._settings.top_k_final]
            return RetrievalTrace(
                query=query_clean,
                mode=mode,
                filters=filters,
                embedding_model=self._searcher.embedding_model,
                reranker_model=None,
                top_k_candidates=self._settings.top_k_candidates,
                top_k_final=self._settings.top_k_final,
                candidates=candidates,
                final=final,
                tau=None,
                max_rerank_score=None,
                gate_passed=bool(final),
                latencies=StageLatencies(
                    embed_ms=stage1.embed_ms,
                    search_ms=stage1.search_ms,
                    rerank_ms=None,
                ),
            )

        assert self._reranker is not None
        assert effective_tau is not None
        if self._settings.index_scope_variant and self._catalog_titles is None:
            self._catalog_titles = load_catalog_titles(self._catalog_path)
        passages = [
            format_embedding_text(
                hit.chunk,
                scope_variant=self._settings.index_scope_variant,
                catalog_titles=self._catalog_titles,
            )
            for hit in stage1.hits
        ]
        top_n = min(len(stage1.hits), self._settings.top_k_final)
        with self._tracer.start_as_current_span(
            "stage.rerank",
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            span.set_attribute("rerank.model", self._reranker.model_name)
            span.set_attribute("rerank.top_n", top_n)
            t_rerank = time.perf_counter()
            scores = self._reranker.score(query_clean, passages)
            rerank_ms = (time.perf_counter() - t_rerank) * 1000.0

        ranked = sorted(
            zip(stage1.hits, scores, strict=True),
            key=lambda item: (
                -item[1],
                item[0].rrf_rank if item[0].rrf_rank is not None else item[0].stage1_rank,
                item[0].chunk.chunk_id,
            ),
        )

        ordered_chunks: list[RetrievedChunk] = []
        by_chunk_id: dict[str, RetrievedChunk] = {}
        for final_rank, (hit, rerank_score) in enumerate(ranked, start=1):
            retrieved = _to_retrieved_chunk(
                hit,
                citation_id=f"C{final_rank}",
                final_rank=final_rank,
                rerank_score=rerank_score,
            )
            ordered_chunks.append(retrieved)
            by_chunk_id[hit.chunk.chunk_id] = retrieved

        # ``candidates`` mantiene el orden de la etapa 1 con el mismo ``citation_id`` que ``final``.
        candidates = [by_chunk_id[hit.chunk.chunk_id] for hit in stage1.hits]
        final = ordered_chunks[: self._settings.top_k_final]
        max_rerank_score = max(c.rerank_score for c in final if c.rerank_score is not None)
        gate_passed = max_rerank_score >= effective_tau

        return RetrievalTrace(
            query=query_clean,
            mode=mode,
            filters=filters,
            embedding_model=self._searcher.embedding_model,
            reranker_model=self._reranker.model_name,
            top_k_candidates=self._settings.top_k_candidates,
            top_k_final=self._settings.top_k_final,
            candidates=candidates,
            final=final,
            tau=effective_tau,
            max_rerank_score=max_rerank_score,
            gate_passed=gate_passed,
            latencies=StageLatencies(
                embed_ms=stage1.embed_ms,
                search_ms=stage1.search_ms,
                rerank_ms=rerank_ms,
            ),
        )
