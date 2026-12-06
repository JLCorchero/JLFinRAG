"""Dobles pequeños para verificar el pipeline real sin red, modelos ni Qdrant."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from finrag.contracts.generation import (
    AnswerStatus,
    LLMStructuredAnswer,
    ProviderAttempt,
    ProviderOutcome,
)
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.generation.engine import FinRAGEngine
from finrag.generation.providers import ChainResult
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.search import StageOneHit, StageOneResult
from tests.contracts.factories import make_chunk, make_llm_answer


class FakeSearcher:
    """Devuelve resultados controlados o simula un error de recuperación."""

    embedding_model = "fake-embedding-model"

    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, QueryFilters, RetrievalMode]] = []

    def search(
        self,
        query: str,
        filters: QueryFilters,
        mode: RetrievalMode,
    ) -> StageOneResult:
        self.calls.append((query, filters, mode))
        if self.error is not None:
            raise self.error
        first = make_chunk(
            unit_id="art-19",
            articulo="19",
            text="TEXTO-FALSO-DEL-CHUNK-UNO; contenido regulatorio de prueba.",
        )
        second = make_chunk(
            unit_id="art-20",
            articulo="20",
            text="TEXTO-FALSO-DEL-CHUNK-DOS; otro contenido de prueba.",
        )
        hits = [
            StageOneHit(first, 0.9, 1, 0.8, 1, 0.03, 1, 1),
            StageOneHit(second, 0.7, 2, 0.6, 2, 0.02, 2, 2),
        ]
        return StageOneResult(hits=hits, embed_ms=1.0, search_ms=2.0)


class FakeReranker:
    """Reranker determinista para cubrir el flujo del Retriever real."""

    model_name = "fake-reranker-model"

    def __init__(self, score: float = 0.9) -> None:
        self.score_value = score
        self.calls = 0

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        self.calls += 1
        # El resto nunca supera al primero: con score bajo, el máximo queda bajo τ.
        return [self.score_value] + [min(0.7, self.score_value)] * (len(passages) - 1)


class FakeChain:
    """Cadena que entrega un resultado estructurado, devuelve None o lanza."""

    def __init__(
        self,
        parsed: LLMStructuredAnswer | None = None,
        *,
        error: Exception | None = None,
        attempts: int = 1,
    ) -> None:
        self.parsed = parsed or make_llm_answer()
        self.error = error
        self.attempts = attempts
        self.calls = 0

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[LLMStructuredAnswer] = LLMStructuredAnswer,
    ) -> ChainResult:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return ChainResult(
            parsed=self.parsed,
            attempts=[
                ProviderAttempt(
                    provider="fake-provider",
                    model="fake-model",
                    outcome=ProviderOutcome.OK,
                    latency_ms=1.0,
                )
                for _ in range(self.attempts)
            ],
            provider="fake-provider",
            model="fake-model",
        )


def make_engine(
    *,
    mode: RetrievalMode = RetrievalMode.HYBRID_RERANK,
    gate_passed: bool = True,
    chain: FakeChain | None = None,
    searcher: FakeSearcher | None = None,
    tracer_provider=None,
) -> tuple[FinRAGEngine, FakeSearcher, FakeReranker, FakeChain]:
    """Construye un motor real sobre dobles deterministas de sus fronteras."""
    actual_searcher = searcher or FakeSearcher()
    reranker = FakeReranker(score=0.9 if gate_passed else 0.1)
    settings = RetrievalSettings(
        top_k_candidates=2,
        top_k_final=2,
        rerank_tau=0.5,
        _env_file=None,
    )
    retriever = Retriever(
        actual_searcher,
        reranker,
        settings,
        tracer_provider=tracer_provider,
    )
    actual_chain = chain or FakeChain()
    engine = FinRAGEngine(
        retriever,
        actual_chain,
        tau=0.5 if mode is RetrievalMode.HYBRID_RERANK else None,
        tracer_provider=tracer_provider,
    )
    return engine, actual_searcher, reranker, actual_chain


def make_declined_chain() -> FakeChain:
    """Cadena falsa cuya respuesta estructurada es una abstención del modelo."""
    return FakeChain(make_llm_answer(status=AnswerStatus.ABSTAINED))
