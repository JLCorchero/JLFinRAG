"""Tests de búsqueda etapa 1 (denso e híbrido RRF con traza por rama) — T2.5."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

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

ALIAS = "finrag_chunks"
_T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def _mini_corpus() -> list:
    """Mini corpus con varias normas y textos diferenciados para denso/disperso."""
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
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="art-5",
            articulo="5",
            apartado=None,
            text="Prácticas de inteligencia artificial prohibidas por riesgo inaceptable.",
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
            text="Considerando excluido del índice.",
        ),
    ]


@pytest.fixture()
def indexed_env(tmp_path: Path) -> tuple[QdrantClient, FakeEmbedder, RetrievalSettings]:
    """Construye un índice en memoria con ``build_index`` para los tests."""
    chunks_path = tmp_path / "chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in _mini_corpus():
            f.write(json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False) + "\n")

    client = QdrantClient(":memory:")
    embedder = FakeEmbedder(dim=16)
    build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=tmp_path / "cache",
        now=_T0,
    )
    settings = RetrievalSettings(
        qdrant_collection_alias=ALIAS,
        top_k_candidates=5,
        top_k_final=3,
        rrf_k=60,
        rerank_tau=None,
        _env_file=None,
    )
    return client, embedder, settings


class _SpyClient:
    """Envoltorio espía para contar las llamadas a Qdrant."""

    def __init__(self, inner: QdrantClient) -> None:
        self._inner = inner
        self.query_points_calls = 0
        self.query_batch_points_calls = 0

    def query_points(self, *args, **kwargs):
        self.query_points_calls += 1
        return self._inner.query_points(*args, **kwargs)

    def query_batch_points(self, *args, **kwargs):
        self.query_batch_points_calls += 1
        return self._inner.query_batch_points(*args, **kwargs)


def test_dense_hace_una_sola_peticion_y_rellena_solo_dense(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
) -> None:
    """En modo ``dense`` se hace 1 petición y solo se rellenan ``dense_*``."""
    client, embedder, settings = indexed_env
    spy = _SpyClient(client)
    searcher = HybridSearcher(spy, embedder, settings)  # type: ignore[arg-type]

    result = searcher.search("incidentes graves TIC", QueryFilters(), RetrievalMode.DENSE)

    assert spy.query_points_calls == 1
    assert spy.query_batch_points_calls == 0
    assert len(result.hits) == 5
    assert result.embed_ms >= 0.0
    assert result.search_ms >= 0.0
    for idx, hit in enumerate(result.hits, start=1):
        assert hit.stage1_rank == idx
        assert hit.dense_rank == idx
        assert hit.dense_score is not None
        assert hit.sparse_score is None
        assert hit.sparse_rank is None
        assert hit.rrf_score is None
        assert hit.rrf_rank is None


@pytest.mark.parametrize("mode", [RetrievalMode.HYBRID, RetrievalMode.HYBRID_RERANK])
def test_hybrid_coincide_con_rrf_referencia_y_traza_ramas(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
    mode: RetrievalMode,
) -> None:
    """En modos híbridos el orden coincide con ``reciprocal_rank_fusion`` y traza ramas."""
    client, embedder, settings = indexed_env
    spy = _SpyClient(client)
    searcher = HybridSearcher(spy, embedder, settings)  # type: ignore[arg-type]
    query = "incidentes graves TIC"

    result = searcher.search(query, QueryFilters(), mode)

    assert spy.query_batch_points_calls == 1
    assert spy.query_points_calls == 0
    assert len(result.hits) > 0
    for idx, hit in enumerate(result.hits, start=1):
        assert hit.stage1_rank == idx
        assert hit.rrf_rank == idx
        assert hit.rrf_score is not None
        assert hit.dense_score is not None or hit.sparse_score is not None

    # Comprobar congruencia con la función de referencia de qdrant-client.
    embedded = embedder.encode_query(query)
    dense = client.query_points(
        collection_name=ALIAS,
        query=list(embedded.dense),
        using="dense",
        search_params=models.SearchParams(exact=True),
        limit=settings.top_k_candidates,
    ).points
    sparse = client.query_points(
        collection_name=ALIAS,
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
        ranking_constant_k=settings.rrf_k,
    )
    ref_ids = [p.payload["chunk_id"] for p in referencia]
    assert [h.chunk.chunk_id for h in result.hits] == ref_ids


def test_filtro_por_norma_y_sin_coincidencias(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
) -> None:
    """El filtro por norma restringe los hits y un filtro vacío devuelve ``[]``."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)

    filtrado = searcher.search(
        "inteligencia artificial",
        QueryFilters(normas=[Norma.DORA]),
        RetrievalMode.HYBRID,
    )
    assert len(filtrado.hits) == 2
    assert all(h.chunk.norma is Norma.DORA for h in filtrado.hits)

    for mode in (RetrievalMode.DENSE, RetrievalMode.HYBRID):
        vacio = searcher.search(
            "inteligencia artificial",
            QueryFilters(normas=[Norma.BDE_CIRCULAR_5_2012]),
            mode,
        )
        assert vacio.hits == []


def test_consulta_disperso_vacio_en_hybrid_degrada_a_denso(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
) -> None:
    """Una consulta sin tokens (``"???"``) en ``hybrid`` devuelve hits densos sin error."""
    client, embedder, settings = indexed_env
    spy = _SpyClient(client)
    searcher = HybridSearcher(spy, embedder, settings)  # type: ignore[arg-type]

    result = searcher.search("???", QueryFilters(), RetrievalMode.HYBRID)

    assert spy.query_points_calls == 1
    assert spy.query_batch_points_calls == 0
    assert len(result.hits) == 5
    for idx, hit in enumerate(result.hits, start=1):
        assert hit.dense_rank == idx
        assert hit.dense_score is not None
        assert hit.sparse_score is None
        assert hit.sparse_rank is None
        assert hit.rrf_rank == idx
        assert hit.rrf_score == pytest.approx(1.0 / (settings.rrf_k + idx - 1))


def test_guarda_inconsistencia_lanza_runtime_error(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
) -> None:
    """Si un hit fusionado no aparece en ninguna rama, lanza ``RuntimeError`` con su id."""
    _client, embedder, settings = indexed_env
    chunk = _mini_corpus()[0]

    class _BrokenBatchClient:
        def query_batch_points(self, *args, **kwargs):
            punto_huerfano = SimpleNamespace(
                id="id-inexistente-999",
                score=0.5,
                payload=chunk.model_dump(mode="json"),
            )
            return [
                SimpleNamespace(points=[]),
                SimpleNamespace(points=[]),
                SimpleNamespace(points=[punto_huerfano]),
            ]

    searcher = HybridSearcher(_BrokenBatchClient(), embedder, settings)  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="id-inexistente-999"):
        searcher.search("incidentes", QueryFilters(), RetrievalMode.HYBRID)


def test_determinismo_dos_llamadas_identicas(
    indexed_env: tuple[QdrantClient, FakeEmbedder, RetrievalSettings],
) -> None:
    """Dos llamadas idénticas devuelven exactamente los mismos chunks y puntuaciones."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)

    r1 = searcher.search("custodia criptoactivos", QueryFilters(), RetrievalMode.HYBRID)
    r2 = searcher.search("custodia criptoactivos", QueryFilters(), RetrievalMode.HYBRID)

    assert [(h.chunk.chunk_id, h.rrf_score, h.dense_score, h.sparse_score) for h in r1.hits] == [
        (h.chunk.chunk_id, h.rrf_score, h.dense_score, h.sparse_score) for h in r2.hits
    ]
