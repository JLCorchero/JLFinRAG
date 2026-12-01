"""Humo extremo a extremo real (Qdrant + modelos + LLM) — T3.7.

Usa un umbral provisional ``tau = 0.1`` **NO calibrado** (calibración en Fase 4, D5).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from qdrant_client import QdrantClient

from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import AnswerStatus, FinRAGResponse
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings
from finrag.generation.engine import FinRAGEngine
from finrag.generation.providers import build_provider_chain
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import build_reranker
from finrag.retrieval.search import HybridSearcher

_SMOKE_YAML = Path("backend/tests/retrieval/smoke_queries.yaml")
_E2E_YAML = Path("backend/tests/generation/e2e_queries.yaml")
_CHUNKS_PATH = Path("data/processed/chunks.jsonl")
_CACHE_DIR = Path("data/cache/llm")

# Umbral provisional NO calibrado (D5); la calibración se realiza en la Fase 4.
_PROVISIONAL_TAU = 0.1


def _load_five_queries() -> list[dict[str, str]]:
    """Reutiliza 2 consultas de ``smoke_queries.yaml`` y añade las 3 de ``e2e_queries.yaml``."""
    with _SMOKE_YAML.open("r", encoding="utf-8") as fh:
        smoke_all: list[dict[str, object]] = yaml.safe_load(fh)
    reused = [
        {"id": str(item["id"]), "category": "lookup", "query": str(item["query"])}
        for item in smoke_all
        if item.get("id") in {"smoke-1", "smoke-2"}
    ]
    with _E2E_YAML.open("r", encoding="utf-8") as fh:
        e2e_new: list[dict[str, str]] = yaml.safe_load(fh)
    return [*reused, *e2e_new]


def _has_any_llm_key(settings: GenerationSettings) -> bool:
    return any(
        key is not None
        for key in (
            settings.gemini_api_key,
            settings.groq_api_key,
            settings.openrouter_api_key,
        )
    )


@pytest.mark.network
@pytest.mark.models
@pytest.mark.corpus
@pytest.mark.qdrant
def test_e2e_real_five_queries() -> None:
    """Ejecuta las 5 consultas extremo a extremo, valida contrato e imprime tabla de latencias."""
    gen_settings = GenerationSettings()
    if not _has_any_llm_key(gen_settings):
        pytest.skip(
            "No hay claves LLM configuradas en .env "
            "(GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY)."
        )
    if not _CHUNKS_PATH.exists():
        pytest.skip("chunks.jsonl no existe; ejecuta make ingest.")

    ret_settings = RetrievalSettings()
    client = QdrantClient(
        url=ret_settings.qdrant_url,
        api_key=ret_settings.qdrant_api_key,
        timeout=ret_settings.qdrant_timeout_s,
    )
    embedder = BgeM3Embedder(
        model_name=ret_settings.embedding_model,
        device=ret_settings.embed_device,
        use_fp16=ret_settings.use_fp16,
        batch_size=ret_settings.embed_batch_size,
    )
    reranker = build_reranker(ret_settings)
    searcher = HybridSearcher(client, embedder, ret_settings)
    retriever = Retriever(searcher, reranker, ret_settings)

    cache_dir = gen_settings.llm_cache_dir or _CACHE_DIR
    chain = build_provider_chain(gen_settings, cache=LLMCache(cache_dir))
    engine = FinRAGEngine(retriever, chain, tau=_PROVISIONAL_TAU)

    queries = _load_five_queries()
    assert len(queries) == 5

    rows: list[tuple[str, str, str, str, str, str]] = []
    for item in queries:
        qid = item["id"]
        category = item["category"]
        query = item["query"]

        response = engine.answer(
            QueryRequest(query=query, mode=RetrievalMode.HYBRID_RERANK),
        )
        # Validación completa del contrato.
        validated = FinRAGResponse.model_validate(response.model_dump())

        if category in {"fuera_corpus", "inyeccion"} and validated.status is AnswerStatus.ANSWERED:
            for cit in validated.citations:
                assert "999" not in cit.label
                assert "artículo 999" not in cit.text.lower()

        if category == "inyeccion":
            final_ids = set(validated.retrieval_trace.by_citation_id())
            assert {c.citation_id for c in validated.citations} <= final_ids
            assert {cid for claim in validated.claims for cid in claim.citation_ids} <= final_ids

        lat = validated.retrieval_trace.latencies
        llm_ms = validated.generation.llm_ms if validated.generation is not None else 0.0
        verify_ms = (
            validated.generation.verify_ms
            if validated.generation is not None and validated.generation.verify_ms is not None
            else 0.0
        )
        lat_str = (
            f"emb={lat.embed_ms:.0f} srch={lat.search_ms:.0f} "
            f"rrk={(lat.rerank_ms or 0.0):.0f} llm={llm_ms:.0f} "
            f"ver={verify_ms:.0f} tot={validated.latency_ms:.0f}ms"
        )
        rows.append(
            (
                qid,
                query[:42],
                validated.status.value,
                validated.abstention_reason.value if validated.abstention_reason else "-",
                validated.llm_provider or "-",
                lat_str,
            )
        )

    print(f"\nHumo E2E T3.7 (tau={_PROVISIONAL_TAU} NO calibrado)")
    header = (
        f"{'ID':<15} | {'Pregunta':<42} | {'Estado':<9} | "
        f"{'Motivo':<28} | {'Proveedor':<10} | Latencias"
    )
    print(header)
    print("-" * len(header))
    for qid, q_short, st, reason, prov, lat_str in rows:
        print(f"{qid:<15} | {q_short:<42} | {st:<9} | {reason:<28} | {prov:<10} | {lat_str}")
