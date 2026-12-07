"""Construcción de las dependencias de producción de la API."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from opentelemetry.trace import TracerProvider
from qdrant_client import QdrantClient

from finrag.api.deps import ApiDeps
from finrag.api.health import QdrantHealthProbe
from finrag.api.rate_limit import RateLimiter, RateLimitSettings
from finrag.api.served_config import load_served_tau
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings
from finrag.generation.engine import FinRAGEngine
from finrag.generation.providers import build_provider_chain
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import build_reranker
from finrag.retrieval.search import HybridSearcher


def build_production_deps(
    repo_root: Path,
    *,
    tracer_provider: TracerProvider | None = None,
) -> tuple[ApiDeps, Callable[[], None]]:
    """Construye las dependencias reales y devuelve su función de cierre."""
    retrieval_settings = RetrievalSettings()
    generation_settings = GenerationSettings()
    rate_limit_settings = RateLimitSettings()
    client = QdrantClient(
        url=retrieval_settings.qdrant_url,
        api_key=retrieval_settings.qdrant_api_key,
        timeout=retrieval_settings.qdrant_timeout_s,
    )

    try:
        embedder = BgeM3Embedder(
            model_name=retrieval_settings.embedding_model,
            device=retrieval_settings.embed_device,
            use_fp16=retrieval_settings.use_fp16,
            batch_size=retrieval_settings.embed_batch_size,
        )
        reranker = build_reranker(retrieval_settings)
        searcher = HybridSearcher(client, embedder, retrieval_settings)
        retriever = Retriever(
            searcher, reranker, retrieval_settings, tracer_provider=tracer_provider
        )
        cache_dir = generation_settings.llm_cache_dir or repo_root / "data/cache/llm"
        chain = build_provider_chain(generation_settings, cache=LLMCache(cache_dir))
        tau = load_served_tau(
            repo_root / "eval/config/tau.json",
            retrieval_settings.reranker_model,
            retrieval_settings.reranker_backend,
        )
        engine = FinRAGEngine(retriever, chain, tau=tau, tracer_provider=tracer_provider)
        deps = ApiDeps(
            health=QdrantHealthProbe(
                client=client,
                collection_alias=retrieval_settings.qdrant_collection_alias,
                retrieval_settings=retrieval_settings,
                generation_settings=generation_settings,
            ),
            manifest_path=repo_root / "eval/config/ablation_manifest.yaml",
            reports_dir=repo_root / "eval/reports",
            engine=engine,
            rate_limiter=RateLimiter(
                per_minute=rate_limit_settings.rate_limit_per_minute,
                per_day=rate_limit_settings.rate_limit_per_day,
                max_ips=rate_limit_settings.rate_limit_max_ips,
                clock=lambda: datetime.now(UTC),
            ),
            trusted_proxies=rate_limit_settings.rate_limit_trusted_proxies,
        )
    except Exception:
        client.close()
        raise

    return deps, client.close
