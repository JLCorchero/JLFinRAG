"""Búsqueda etapa 1: denso e híbrido RRF con traza por rama (Fase 2, T2.5)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient, models

from finrag.contracts.legal import LegalChunk
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import EmbeddedText, Embedder
from finrag.retrieval.filters import build_qdrant_filter


@dataclass(frozen=True)
class StageOneHit:
    """Resultado individual de la etapa 1 con puntuaciones y rangos por rama."""

    chunk: LegalChunk
    dense_score: float | None
    dense_rank: int | None
    sparse_score: float | None
    sparse_rank: int | None
    rrf_score: float | None
    rrf_rank: int | None
    stage1_rank: int


@dataclass(frozen=True)
class StageOneResult:
    """Resultado completo de la etapa 1 junto con sus latencias."""

    hits: list[StageOneHit]
    embed_ms: float
    search_ms: float


class HybridSearcher:
    """Ejecutor de búsqueda etapa 1 en Qdrant (denso o híbrido RRF con traza)."""

    def __init__(
        self,
        client: QdrantClient,
        embedder: Embedder,
        settings: RetrievalSettings,
    ) -> None:
        self._client = client
        self._embedder = embedder
        self._settings = settings

    @property
    def embedding_model(self) -> str:
        """Nombre del modelo de embeddings usado en la etapa 1."""
        return self._embedder.model_name

    def search(
        self,
        query: str,
        filters: QueryFilters,
        mode: RetrievalMode,
    ) -> StageOneResult:
        """Ejecuta la etapa 1 sobre el alias configurado y devuelve ``StageOneResult``."""
        t_embed = time.perf_counter()
        embedded = self._embedder.encode_query(query)
        embed_ms = (time.perf_counter() - t_embed) * 1000.0

        qdrant_filter = build_qdrant_filter(filters)
        t_search = time.perf_counter()
        if mode is RetrievalMode.DENSE:
            hits = self._search_dense(embedded, qdrant_filter)
        elif not embedded.sparse_indices:
            hits = self._search_dense_as_hybrid(embedded, qdrant_filter)
        else:
            hits = self._search_hybrid(embedded, qdrant_filter)
        search_ms = (time.perf_counter() - t_search) * 1000.0

        return StageOneResult(hits=hits, embed_ms=embed_ms, search_ms=search_ms)

    def _search_dense(
        self,
        embedded: EmbeddedText,
        qdrant_filter: models.Filter | None,
    ) -> list[StageOneHit]:
        """Una única ``query_points`` sobre el vector denso."""
        response = self._client.query_points(
            collection_name=self._settings.qdrant_collection_alias,
            query=list(embedded.dense),
            using="dense",
            query_filter=qdrant_filter,
            search_params=models.SearchParams(exact=True),
            limit=self._settings.top_k_candidates,
            with_payload=True,
        )
        return [
            StageOneHit(
                chunk=LegalChunk.model_validate(point.payload),
                dense_score=float(point.score),
                dense_rank=rank,
                sparse_score=None,
                sparse_rank=None,
                rrf_score=None,
                rrf_rank=None,
                stage1_rank=rank,
            )
            for rank, point in enumerate(response.points, start=1)
        ]

    def _search_dense_as_hybrid(
        self,
        embedded: EmbeddedText,
        qdrant_filter: models.Filter | None,
    ) -> list[StageOneHit]:
        """Degradación determinista cuando la consulta no tiene términos dispersos.

        Qdrant documenta que ``RrfQuery`` requiere 2+ prefetches; por eso se lanza
        una única búsqueda densa y se calcula en Python el rango y la puntuación
        RRF equivalentes (``1 / (rrf_k + dense_rank - 1)``).
        """
        response = self._client.query_points(
            collection_name=self._settings.qdrant_collection_alias,
            query=list(embedded.dense),
            using="dense",
            query_filter=qdrant_filter,
            search_params=models.SearchParams(exact=True),
            limit=self._settings.top_k_candidates,
            with_payload=True,
        )
        rrf_k = self._settings.rrf_k
        return [
            StageOneHit(
                chunk=LegalChunk.model_validate(point.payload),
                dense_score=float(point.score),
                dense_rank=rank,
                sparse_score=None,
                sparse_rank=None,
                rrf_score=1.0 / (rrf_k + rank - 1),
                rrf_rank=rank,
                stage1_rank=rank,
            )
            for rank, point in enumerate(response.points, start=1)
        ]

    def _search_hybrid(
        self,
        embedded: EmbeddedText,
        qdrant_filter: models.Filter | None,
    ) -> list[StageOneHit]:
        """Una ``query_batch_points`` con ramas densa, dispersa y fusión RRF."""
        dense_vec = list(embedded.dense)
        sparse_vec = models.SparseVector(
            indices=list(embedded.sparse_indices),
            values=list(embedded.sparse_values),
        )
        exact_params = models.SearchParams(exact=True)
        limit = self._settings.top_k_candidates
        rrf_k = self._settings.rrf_k

        responses = self._client.query_batch_points(
            collection_name=self._settings.qdrant_collection_alias,
            requests=[
                models.QueryRequest(
                    query=dense_vec,
                    using="dense",
                    filter=qdrant_filter,
                    params=exact_params,
                    limit=limit,
                    with_payload=False,
                ),
                models.QueryRequest(
                    query=sparse_vec,
                    using="sparse",
                    filter=qdrant_filter,
                    params=exact_params,
                    limit=limit,
                    with_payload=False,
                ),
                models.QueryRequest(
                    prefetch=[
                        models.Prefetch(
                            query=dense_vec,
                            using="dense",
                            filter=qdrant_filter,
                            params=exact_params,
                            limit=limit,
                        ),
                        models.Prefetch(
                            query=sparse_vec,
                            using="sparse",
                            filter=qdrant_filter,
                            params=exact_params,
                            limit=limit,
                        ),
                    ],
                    query=models.RrfQuery(rrf=models.Rrf(k=rrf_k)),
                    limit=2 * limit,
                    with_payload=True,
                ),
            ],
        )

        dense_sorted = sorted(
            responses[0].points,
            key=lambda point: (-float(point.score), str(point.id)),
        )
        dense_by_id = {
            str(point.id): (rank, float(point.score))
            for rank, point in enumerate(dense_sorted, start=1)
        }
        sparse_sorted = sorted(
            responses[1].points,
            key=lambda point: (-float(point.score), str(point.id)),
        )
        sparse_by_id = {
            str(point.id): (rank, float(point.score))
            for rank, point in enumerate(sparse_sorted, start=1)
        }

        candidates: list[tuple[float, int, str, dict[str, Any]]] = []
        for point in responses[2].points:
            pid = str(point.id)
            dense_entry = dense_by_id.get(pid)
            sparse_entry = sparse_by_id.get(pid)
            if dense_entry is None and sparse_entry is None:
                raise RuntimeError(
                    f"El punto '{pid}' devuelto por la fusión RRF no aparece en ninguna rama"
                )
            dense_rank, dense_score = dense_entry if dense_entry is not None else (None, None)
            sparse_rank, sparse_score = sparse_entry if sparse_entry is not None else (None, None)
            branch_ranks = [r for r in (dense_rank, sparse_rank) if r is not None]
            min_branch_rank = min(branch_ranks)
            chunk = LegalChunk.model_validate(point.payload)
            rrf_score = float(point.score)
            candidates.append(
                (
                    -rrf_score,
                    min_branch_rank,
                    chunk.chunk_id,
                    {
                        "chunk": chunk,
                        "dense_score": dense_score,
                        "dense_rank": dense_rank,
                        "sparse_score": sparse_score,
                        "sparse_rank": sparse_rank,
                        "rrf_score": rrf_score,
                    },
                )
            )

        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        return [
            StageOneHit(**payload, rrf_rank=rank, stage1_rank=rank)
            for rank, (_, _, _, payload) in enumerate(candidates[:limit], start=1)
        ]
