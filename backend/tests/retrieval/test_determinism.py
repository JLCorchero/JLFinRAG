"""Tests de determinismo en recuperación y reranking (T4.8a)."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.retrieval.config import RetrievalSettings, configure_torch_determinism
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import TransformersReranker, _order_passages_by_length
from finrag.retrieval.search import HybridSearcher
from tests.contracts.factories import make_chunk
from tests.retrieval.fakes import FakeEmbedder


class _SpyTiedQdrantClient:
    """Cliente Qdrant falso que devuelve empates exactos de RRF en orden permutado."""

    def __init__(self, rrf_orders: list[list[tuple[str, float]]]) -> None:
        self._rrf_orders = list(rrf_orders)
        self.calls = 0
        self.rrf_limits: list[int] = []
        chunks = [
            make_chunk(
                norma=Norma.DORA,
                doc_id="32022R2554",
                unit_id=f"art-{idx}",
                articulo=str(idx),
                text=f"Contenido del artículo {idx}.",
            )
            for idx in (1, 2, 3, 4)
        ]
        self._chunks = {chunk.chunk_id: chunk for chunk in chunks}

    def query_batch_points(
        self, collection_name: str, requests: list[Any]
    ) -> list[SimpleNamespace]:
        self.rrf_limits.append(int(requests[2].limit))
        order = self._rrf_orders[self.calls]
        self.calls += 1

        # Rama densa: art-1 (rank 1), art-2 (rank 2), art-3 y art-4 empatados en score (0.70)
        dense_points = [
            SimpleNamespace(id="32022R2554:art-1:0", score=0.90),
            SimpleNamespace(id="32022R2554:art-2:0", score=0.80),
            SimpleNamespace(id="32022R2554:art-3:0", score=0.70),
            SimpleNamespace(id="32022R2554:art-4:0", score=0.70),
        ]
        sparse_points = [
            SimpleNamespace(id="32022R2554:art-4:0", score=0.50),
        ]
        rrf_points = [
            SimpleNamespace(
                id=cid,
                score=score,
                payload=self._chunks[cid].model_dump(mode="json"),
            )
            for cid, score in order
        ]
        return [
            SimpleNamespace(points=dense_points),
            SimpleNamespace(points=sparse_points),
            SimpleNamespace(points=rrf_points),
        ]


def test_ca1_search_hybrid_desempate_y_limite_doble() -> None:
    """CA1/CA4: ``_search_hybrid`` pide 2x limit, desempata por ``(-rrf, min_rank, chunk_id)``."""
    tied_score = 1.0 / 62.0
    c1, c2, c3 = "32022R2554:art-1:0", "32022R2554:art-2:0", "32022R2554:art-3:0"
    order_1 = [(c3, tied_score), (c2, tied_score), (c1, tied_score)]
    order_2 = [(c1, tied_score), (c3, tied_score), (c2, tied_score)]

    client = _SpyTiedQdrantClient([order_1, order_2])
    settings = RetrievalSettings(top_k_candidates=2, top_k_final=2, _env_file=None)
    searcher = HybridSearcher(client, FakeEmbedder(dim=8), settings)  # type: ignore[arg-type]

    hits_1 = searcher.search("consulta", QueryFilters(), mode=RetrievalMode.HYBRID).hits
    hits_2 = searcher.search("consulta", QueryFilters(), mode=RetrievalMode.HYBRID).hits

    assert client.rrf_limits == [4, 4]
    ids_1 = [h.chunk.chunk_id for h in hits_1]
    ids_2 = [h.chunk.chunk_id for h in hits_2]
    assert ids_1 == ids_2 == [c1, c2]


def test_ca2_order_passages_by_length_clave_total_y_estable() -> None:
    """CA2/CA4: ``_order_passages_by_length`` ordena por ``(-longitud, índice_original)``."""

    class _DummyTokenizer:
        def __call__(
            self, queries: list[str], passages: list[str], **kwargs: Any
        ) -> dict[str, Any]:
            return {"input_ids": [[1] * len(p) for p in passages]}

    tok = _DummyTokenizer()
    # Longitudes iguales: debe preservar el orden de índice [0, 1, 2]
    assert _order_passages_by_length(tok, "q", ["aaaa", "bbbb", "cccc"], 512) == [0, 1, 2]
    # Longitudes mixtas con empates: mayor primero, empates por índice original
    assert _order_passages_by_length(tok, "q", ["aa", "bbbb", "cc", "dddd"], 512) == [1, 3, 0, 2]


def test_ca3_retrieval_settings_torch_threads_y_determinismo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA3: ``RetrievalSettings.torch_threads`` y ``configure_torch_determinism``."""
    monkeypatch.delenv("TORCH_THREADS", raising=False)
    settings_default = RetrievalSettings(_env_file=None)
    assert settings_default.torch_threads is None

    settings_custom = RetrievalSettings(torch_threads=2, _env_file=None)
    assert settings_custom.torch_threads == 2

    with pytest.raises(ValidationError):
        RetrievalSettings(torch_threads=0, _env_file=None)

    calls: list[tuple[str, Any]] = []
    fake_torch = SimpleNamespace(
        set_num_threads=lambda n: calls.append(("threads", n)),
        set_num_interop_threads=lambda n: calls.append(("interop", n)),
        use_deterministic_algorithms=lambda mode, warn_only=False: calls.append(
            ("det", (mode, warn_only))
        ),
        get_num_threads=lambda: 4,
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)

    configure_torch_determinism(num_threads=2)
    assert ("threads", 2) in calls
    assert ("interop", 1) in calls
    assert ("det", (True, True)) in calls


@pytest.mark.models
@pytest.mark.qdrant
def test_ca5_integracion_hybrid_rerank_minilm_determinista() -> None:
    """CA5: 3 pasadas consecutivas de MiniLM en contenedor dan resultados idénticos a 1e-6."""
    from qdrant_client import QdrantClient

    from finrag.retrieval.embedder import BgeM3Embedder

    configure_torch_determinism()
    settings = RetrievalSettings(
        reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        reranker_backend="transformers",
        top_k_candidates=10,
        top_k_final=5,
        _env_file=None,
    )
    client = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        timeout=settings.qdrant_timeout_s,
    )
    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    reranker = TransformersReranker(
        model_name=settings.reranker_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        max_length=settings.rerank_max_length,
        batch_size=settings.rerank_batch_size,
    )
    retriever = Retriever(HybridSearcher(client, embedder, settings), reranker, settings)

    queries = [
        "¿Qué exige DORA sobre notificación de incidentes graves?",
        "¿Cuáles son las prácticas de inteligencia artificial prohibidas en el RIA?",
        (
            "¿Qué obligaciones de reserva tienen los emisores de fichas referenciadas "
            "a activos en MiCA?"
        ),
        "¿Qué frecuencia mínima exige DORA para las pruebas de penetración basadas en amenazas?",
        "¿Qué información exige la Circular 5/2012 del Banco de España sobre transparencia?",
    ]

    baselines: list[tuple[list[str], float | None]] = []
    for run_idx in range(3):
        for q_idx, query in enumerate(queries):
            trace = retriever.retrieve(query, mode=RetrievalMode.HYBRID_RERANK, tau=0.0)
            art_ids = [c.chunk.article_id for c in trace.final]
            if run_idx == 0:
                baselines.append((art_ids, trace.max_rerank_score))
            else:
                base_ids, base_score = baselines[q_idx]
                assert art_ids == base_ids
                if base_score is not None and trace.max_rerank_score is not None:
                    assert trace.max_rerank_score == pytest.approx(base_score, abs=1e-6)
