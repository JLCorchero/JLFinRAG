"""Tests de humo sobre el corpus real con ``bge-m3`` y ``bge-reranker-v2-m3`` — T2.8."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from qdrant_client import QdrantClient

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.indexer import build_index
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import BgeReranker
from finrag.retrieval.search import HybridSearcher

_CHUNKS_PATH = Path("data/processed/chunks.jsonl")
_CACHE_DIR = Path("data/processed/embeddings")
_SMOKE_YAML = Path("backend/tests/retrieval/smoke_queries.yaml")
_ALIAS = "finrag_chunks_smoke"


@pytest.fixture(scope="module")
def smoke_retriever() -> tuple[Retriever, BgeReranker, list[dict[str, object]]]:
    """Carga los modelos y construye el índice en memoria una sola vez."""
    if not _CHUNKS_PATH.exists():
        pytest.skip("chunks.jsonl no existe; ejecuta make ingest")
    embedder = BgeM3Embedder(device="cpu", use_fp16=False)
    reranker = BgeReranker(device="cpu", use_fp16=False, max_length=640)
    client = QdrantClient(":memory:")
    build_index(
        client,
        _CHUNKS_PATH,
        embedder,
        alias=_ALIAS,
        cache_dir=_CACHE_DIR,
    )
    settings = RetrievalSettings(
        qdrant_collection_alias=_ALIAS,
        top_k_candidates=20,
        top_k_final=5,
        rrf_k=60,
        rerank_tau=None,
        _env_file=None,
    )
    searcher = HybridSearcher(client, embedder, settings)
    retriever = Retriever(searcher, reranker, settings)
    with _SMOKE_YAML.open("r", encoding="utf-8") as f:
        queries: list[dict[str, object]] = yaml.safe_load(f)
    return retriever, reranker, queries


def _expected_rank(trace, expected_ids: set[str]) -> str:
    for item in trace.final:
        if item.chunk.article_id in expected_ids:
            return str(item.final_rank)
    return "—"


@pytest.mark.models
@pytest.mark.corpus
def test_humo_corpus_real_tres_modos(
    smoke_retriever: tuple[Retriever, BgeReranker, list[dict[str, object]]],
) -> None:
    """Ejecuta las 8 consultas de humo en los 3 modos, imprime tabla y mide truncado."""
    retriever, reranker, queries = smoke_retriever
    modes = [RetrievalMode.DENSE, RetrievalMode.HYBRID, RetrievalMode.HYBRID_RERANK]

    rows: list[tuple[str, str, str, str]] = []
    hybrid_rerank_hits = 0
    over_512 = 0
    over_640 = 0
    total_pairs = 0

    for item in queries:
        qid = str(item["id"])
        query = str(item["query"])
        expected = {str(x) for x in item["expected_article_ids"]}  # type: ignore[attr-defined]
        ranks: dict[RetrievalMode, str] = {}

        for mode in modes:
            tau = 0.0 if mode is RetrievalMode.HYBRID_RERANK else None
            trace = retriever.retrieve(query, mode=mode, tau=tau)
            ranks[mode] = _expected_rank(trace, expected)
            if mode is RetrievalMode.HYBRID_RERANK:
                if ranks[mode] != "—":
                    hybrid_rerank_hits += 1
                passages = [c.chunk.embedding_text for c in trace.candidates]
                total_pairs += len(passages)
                over_512 += reranker.count_overlength(query, passages, max_length=512)
                over_640 += reranker.count_overlength(query, passages, max_length=640)

        rows.append(
            (
                qid,
                ranks[RetrievalMode.DENSE],
                ranks[RetrievalMode.HYBRID],
                ranks[RetrievalMode.HYBRID_RERANK],
            )
        )

    print("\nConsulta   | dense | hybrid | hybrid_rerank")
    print("-----------+-------+--------+--------------")
    for qid, r_d, r_h, r_hr in rows:
        print(f"{qid:<10} | {r_d:^5} | {r_h:^6} | {r_hr:^13}")
    print(f"Aciertos top-5 (hybrid_rerank): {hybrid_rerank_hits}/{len(queries)}")
    print(
        f"count_overlength sobre {total_pairs} pares candidatos: "
        f"max_length=512 -> {over_512}, max_length=640 -> {over_640}"
    )

    assert hybrid_rerank_hits >= 7


@pytest.mark.models
@pytest.mark.corpus
def test_humo_filtro_smoke_5(
    smoke_retriever: tuple[Retriever, BgeReranker, list[dict[str, object]]],
) -> None:
    """En ``smoke-5`` el filtro ``DORA_RTS_ICT_CONTRACTS`` excluye otras normas."""
    retriever, _reranker, queries = smoke_retriever
    smoke_5 = next(q for q in queries if q["id"] == "smoke-5")
    query = str(smoke_5["query"])

    sin_filtro = retriever.retrieve(query, mode=RetrievalMode.HYBRID)
    assert any(c.chunk.norma is not Norma.DORA_RTS_ICT_CONTRACTS for c in sin_filtro.candidates)

    con_filtro = retriever.retrieve(
        query,
        filters=QueryFilters(normas=[Norma.DORA_RTS_ICT_CONTRACTS]),
        mode=RetrievalMode.HYBRID,
    )
    assert len(con_filtro.final) > 0
    assert all(c.chunk.norma is Norma.DORA_RTS_ICT_CONTRACTS for c in con_filtro.candidates)
