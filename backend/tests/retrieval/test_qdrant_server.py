"""Tests contra el servidor Qdrant real en Docker (``http://localhost:6333``) — T2.8."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient, models
from qdrant_client.hybrid.fusion import reciprocal_rank_fusion

from finrag.contracts.legal import Norma, UnitType
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.indexer import build_index
from finrag.retrieval.search import HybridSearcher
from tests.contracts.factories import make_chunk
from tests.retrieval.fakes import FakeEmbedder

_T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def _mini_corpus() -> list:
    return [
        make_chunk(
            norma=Norma.DORA,
            doc_id="32022R2554",
            unit_id="art-19",
            articulo="19",
            apartado="4",
            text="Notificación de incidentes graves relacionados con las TIC ante la autoridad.",
        ),
        make_chunk(
            norma=Norma.DORA,
            doc_id="32022R2554",
            unit_id="art-12",
            articulo="12",
            apartado=None,
            text="Políticas de copias de seguridad y procedimientos de restauración de sistemas.",
        ),
        make_chunk(
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="art-4",
            articulo="4",
            apartado=None,
            text="Alfabetización en materia de inteligencia artificial para el personal.",
        ),
        make_chunk(
            norma=Norma.MICA,
            doc_id="32023R1114",
            unit_id="art-70",
            articulo="70",
            apartado=None,
            text="Custodia de criptoactivos y fondos de clientes por los proveedores.",
        ),
        make_chunk(
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="cons-1",
            unit_type=UnitType.CONSIDERANDO,
            articulo=None,
            apartado=None,
            sub_chunk_index=0,
            text="Considerando excluido.",
        ),
    ]


@pytest.mark.qdrant
def test_servidor_qdrant_alias_hybrid_rrf_y_disperso_vacio(tmp_path: Path) -> None:
    """Verifica ``build_index``, RRF ``k=60`` y ``"???"`` contra Qdrant real."""
    uid = uuid4().hex[:8]
    alias = f"test_finrag_{uid}"
    model_slug = f"test-qdrant-{uid}"

    class _IsolatedFakeEmbedder(FakeEmbedder):
        model_name = model_slug

    chunks_path = tmp_path / "chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in _mini_corpus():
            f.write(json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False) + "\n")

    client = QdrantClient(url="http://localhost:6333", timeout=30.0)
    embedder = _IsolatedFakeEmbedder(dim=16)
    created_collections: list[str] = []

    try:
        report = build_index(
            client,
            chunks_path,
            embedder,
            alias=alias,
            cache_dir=tmp_path / "cache",
            now=_T0,
        )
        created_collections.append(report.collection)
        assert report.reused is False

        aliases = {a.alias_name: a.collection_name for a in client.get_aliases().aliases}
        assert aliases.get(alias) == report.collection

        settings = RetrievalSettings(
            qdrant_collection_alias=alias,
            top_k_candidates=4,
            top_k_final=2,
            rrf_k=60,
            rerank_tau=None,
            _env_file=None,
        )
        searcher = HybridSearcher(client, embedder, settings)

        query = "copias seguridad restauración sistemas"
        hybrid_res = searcher.search(query, QueryFilters(), RetrievalMode.HYBRID)
        assert len(hybrid_res.hits) == 4

        # Congruencia con reciprocal_rank_fusion(..., ranking_constant_k=60).
        embedded = embedder.encode_query(query)
        dense = client.query_points(
            collection_name=alias,
            query=list(embedded.dense),
            using="dense",
            search_params=models.SearchParams(exact=True),
            limit=settings.top_k_candidates,
        ).points
        sparse = client.query_points(
            collection_name=alias,
            query=models.SparseVector(
                indices=list(embedded.sparse_indices),
                values=list(embedded.sparse_values),
            ),
            using="sparse",
            search_params=models.SearchParams(exact=True),
            limit=settings.top_k_candidates,
        ).points
        referencia = reciprocal_rank_fusion(
            [dense, sparse],
            limit=settings.top_k_candidates,
            ranking_constant_k=60,
        )
        assert [h.chunk.chunk_id for h in hybrid_res.hits] == [
            p.payload["chunk_id"] for p in referencia
        ]
        for hit, ref in zip(hybrid_res.hits, referencia, strict=True):
            assert hit.rrf_score == pytest.approx(ref.score, rel=1e-5)

        # Contraste real rrf_k=2 vs rrf_k=60 en el servidor.
        settings_k2 = RetrievalSettings(
            qdrant_collection_alias=alias,
            top_k_candidates=4,
            top_k_final=2,
            rrf_k=2,
            rerank_tau=None,
            _env_file=None,
        )
        hybrid_k2 = HybridSearcher(client, embedder, settings_k2).search(
            query, QueryFilters(), RetrievalMode.HYBRID
        )
        assert hybrid_k2.hits[0].rrf_score != pytest.approx(hybrid_res.hits[0].rrf_score, rel=1e-2)

        # Consulta sin términos dispersos en modo hybrid → hits densos sin error.
        empty_sparse_res = searcher.search("???", QueryFilters(), RetrievalMode.HYBRID)
        assert len(empty_sparse_res.hits) == 4
        assert all(
            h.dense_score is not None and h.sparse_score is None for h in empty_sparse_res.hits
        )
    finally:
        existing_aliases = {a.alias_name for a in client.get_aliases().aliases}
        if alias in existing_aliases:
            client.update_collection_aliases(
                [models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))]
            )
        for col in created_collections:
            if col.startswith("finrag_chunks_") and f"_{model_slug}_" in col:
                client.delete_collection(col)
