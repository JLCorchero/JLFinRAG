"""Adaptador de RAGAS v0.4+ sin cliente OpenAI por defecto (D5, D6, T4.4)."""

from __future__ import annotations

import asyncio
import logging
import math
import threading
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import anthropic
import openai
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from ragas.cache import CacheInterface, DiskCacheBackend
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms import InstructorBaseRagasLLM, llm_factory
from ragas.metrics.collections import AnswerRelevancy, Faithfulness

from eval.config import EvalJudgeSettings, JudgeProvider, sanitize_cache_segment
from finrag.generation.config import GenerationSettings
from finrag.generation.providers import GROQ_BASE_URL, OPENROUTER_BASE_URL
from finrag.retrieval.embedder import Embedder

logger = logging.getLogger(__name__)


class AsyncScoreMetricProtocol(Protocol):
    """Interfaz mínima de métrica RAGAS v0.4+ con ``ascore`` asíncrono."""

    async def ascore(self, **kwargs: Any) -> Any: ...


class CallBudgetProtocol(Protocol):
    """Presupuesto opcional de llamadas reales a LLM."""

    def can_spend(self, calls: int = 1) -> bool: ...
    def record_real_calls(self, calls: int = 1) -> None: ...
    def mark_exhausted(self) -> None: ...


class BgeM3RagasEmbedding(BaseRagasEmbedding):
    """Adaptador ``BaseRagasEmbedding`` respaldado por el embedder local ``bge-m3`` (D6)."""

    def __init__(
        self,
        embedder: Embedder,
        *,
        cache: CacheInterface | None = None,
    ) -> None:
        self._embedder = embedder
        self._lock = threading.Lock()
        super().__init__(cache=cache)

    def _encode_single(self, text: str) -> list[float]:
        with self._lock:
            return list(self._embedder.encode_query(text).dense)

    def embed_text(self, text: str, **kwargs: Any) -> list[float]:
        """Calcula el vector denso síncrono para un texto."""
        return self._encode_single(text)

    async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
        """Calcula el vector denso de forma asíncrona sin bloquear el bucle."""
        return await asyncio.to_thread(self._encode_single, text)

    def embed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        """Calcula vectores densos síncronos para una lista de textos."""
        if not texts:
            return []
        return [self.embed_text(text, **kwargs) for text in texts]


def build_judge_cache(
    cache_dir: Path,
    *,
    judge_provider: str,
    judge_model: str,
) -> DiskCacheBackend:
    """Crea un ``DiskCacheBackend`` aislado por proveedor y modelo de juez."""
    target = (
        Path(cache_dir)
        / sanitize_cache_segment(judge_provider)
        / sanitize_cache_segment(judge_model)
    )
    target.mkdir(parents=True, exist_ok=True)
    return DiskCacheBackend(cache_dir=str(target))


class CountingCacheProxy(CacheInterface):
    """Proxy sobre ``CacheInterface`` que registra fallos de caché (llamadas reales al LLM)."""

    def __init__(self, inner: CacheInterface, budget: CallBudgetProtocol | None = None) -> None:
        self._inner = inner
        self._budget = budget
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Any:
        self.hits += 1
        return self._inner.get(key)

    def set(self, key: str, value: Any) -> None:
        self.misses += 1
        if self._budget is not None:
            self._budget.record_real_calls(1)
        self._inner.set(key, value)

    def has_key(self, key: str) -> bool:
        return self._inner.has_key(key)


def build_embedding_cache(cache_dir: Path, *, model_name: str) -> DiskCacheBackend:
    """Crea un ``DiskCacheBackend`` aislado por modelo de embeddings."""
    target = Path(cache_dir) / sanitize_cache_segment(model_name)
    target.mkdir(parents=True, exist_ok=True)
    return DiskCacheBackend(cache_dir=str(target))


def resolve_judge_model(judge_provider: JudgeProvider, gen_settings: GenerationSettings) -> str:
    """Devuelve el nombre de modelo configurado para el proveedor juez elegido."""
    if judge_provider is JudgeProvider.ANTHROPIC:
        return EvalJudgeSettings().eval_anthropic_judge_model
    if judge_provider is JudgeProvider.GROQ:
        return EvalJudgeSettings().eval_groq_judge_model
    if judge_provider is JudgeProvider.GEMINI:
        return gen_settings.llm_primary
    return gen_settings.openrouter_model


def build_ragas_judge_llm(
    judge_provider: JudgeProvider | str,
    gen_settings: GenerationSettings,
    *,
    cache: CacheInterface | None = None,
    model: str | None = None,
    timeout_s: float = 30.0,
) -> InstructorBaseRagasLLM:
    """Construye el LLM juez con ``llm_factory`` sin usar nunca el cliente OpenAI por defecto."""
    provider = JudgeProvider(judge_provider)
    judge_settings = EvalJudgeSettings()
    judge_max_tokens = judge_settings.judge_max_output_tokens

    if provider is JudgeProvider.ANTHROPIC:
        api_key = judge_settings.anthropic_api_key
        if api_key is None:
            raise ValueError("ANTHROPIC_API_KEY no configurada para el juez Anthropic.")
        resolved_model = model or resolve_judge_model(provider, gen_settings)
        anthropic_client = anthropic.AsyncAnthropic(
            api_key=api_key.get_secret_value(),
            timeout=timeout_s,
            max_retries=0,
        )
        # Haiku 5.5 no admite temperature, top_p ni top_k: no los enviamos.
        return llm_factory(
            resolved_model,
            provider="anthropic",
            client=anthropic_client,
            cache=cache,
            max_tokens=judge_max_tokens,
        )

    if provider is JudgeProvider.GROQ:
        if gen_settings.groq_api_key is None:
            raise ValueError("GROQ_API_KEY no configurada para el juez Groq.")
        resolved_model = model or resolve_judge_model(provider, gen_settings)
        groq_client = openai.AsyncOpenAI(
            api_key=gen_settings.groq_api_key.get_secret_value(),
            base_url=GROQ_BASE_URL,
            timeout=timeout_s,
            max_retries=0,
        )
        return llm_factory(
            resolved_model,
            provider="openai",
            client=groq_client,
            cache=cache,
            temperature=0.0,
            max_tokens=judge_max_tokens,
        )

    if provider is JudgeProvider.GEMINI:
        if gen_settings.gemini_api_key is None:
            raise ValueError("GEMINI_API_KEY / GOOGLE_API_KEY no configurada para el juez Gemini.")
        resolved_model = model or gen_settings.llm_primary
        client = genai.Client(
            api_key=gen_settings.gemini_api_key.get_secret_value(),
            http_options=genai_types.HttpOptions(
                timeout=int(timeout_s * 1000),
                retry_options=genai_types.HttpRetryOptions(attempts=1),
            ),
        )
        return llm_factory(
            resolved_model,
            provider="google",
            client=client,
            cache=cache,
            temperature=0.0,
            max_tokens=judge_max_tokens,
        )

    if gen_settings.openrouter_api_key is None:
        raise ValueError("OPENROUTER_API_KEY no configurada para el juez OpenRouter.")
    resolved_model = model or gen_settings.openrouter_model
    or_client = openai.AsyncOpenAI(
        api_key=gen_settings.openrouter_api_key.get_secret_value(),
        base_url=OPENROUTER_BASE_URL,
        timeout=timeout_s,
        max_retries=0,
        default_headers={
            "HTTP-Referer": gen_settings.openrouter_http_referer,
            "X-Title": gen_settings.openrouter_app_title,
        },
    )
    extra_kwargs: dict[str, Any] = {}
    if gen_settings.openrouter_disable_reasoning:
        extra_kwargs["extra_body"] = {"reasoning": {"enabled": False}}
    return llm_factory(
        resolved_model,
        provider="openai",
        client=or_client,
        cache=cache,
        temperature=0.0,
        max_tokens=judge_max_tokens,
        **extra_kwargs,
    )


def _is_retryable_judge_error(exc: Exception) -> bool:
    """Determina si un fallo del juez offline admite reintento con espera (D5)."""
    candidates: list[BaseException] = [exc]
    if exc.__cause__ is not None:
        candidates.append(exc.__cause__)
    for item in candidates:
        if isinstance(item, (ValueError, TypeError, KeyError, ImportError)):
            return False
        if type(item).__name__ == "ConfigurationError":
            return False
        if isinstance(item, genai_errors.APIError):
            return item.code is None or item.code == 429 or 500 <= item.code < 600
        if isinstance(item, (openai.APIStatusError, anthropic.APIStatusError)):
            return item.status_code == 429 or 500 <= item.status_code < 600
    return True


def _clamp_unit_score(raw_value: object) -> float | None:
    """Convierte la salida de RAGAS a ``[0.0, 1.0]`` o ``None`` si es NaN/inválida."""
    if raw_value is None:
        return None
    try:
        val = float(raw_value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    return max(0.0, min(1.0, val))


@dataclass(frozen=True, slots=True)
class JudgeTarget:
    """Caso contestado pendiente de puntuar por el juez RAGAS."""

    case_id: str
    question: str
    answer: str
    contexts: list[str]


@dataclass(frozen=True, slots=True)
class JudgeScoreOutcome:
    """Resultado consolidado del juez RAGAS sobre los casos contestados."""

    faithfulness: dict[str, float | None] = field(default_factory=dict)
    answer_relevancy: dict[str, float | None] = field(default_factory=dict)
    skipped_metrics: int = 0
    errors: list[str] = field(default_factory=list)


class RagasJudge:
    """Ejecuta ``Faithfulness`` y ``AnswerRelevancy`` con reintentos y backoff (D5, D6)."""

    def __init__(
        self,
        *,
        faithfulness_metric: AsyncScoreMetricProtocol,
        relevancy_metric: AsyncScoreMetricProtocol,
        max_retries: int = 3,
        backoff_base_s: float = 2.0,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
        cache_tracks_budget: bool = False,
    ) -> None:
        self._faithfulness = faithfulness_metric
        self._relevancy = relevancy_metric
        self._max_retries = max_retries
        self._backoff_base_s = backoff_base_s
        self._sleep_fn = sleep_fn
        self._cache_tracks_budget = cache_tracks_budget

    @classmethod
    def from_settings(
        cls,
        *,
        judge_provider: JudgeProvider | str,
        gen_settings: GenerationSettings,
        embedder: Embedder,
        judge_cache_dir: Path,
        embed_cache_dir: Path,
        strictness: int = 3,
        max_retries: int = 3,
        backoff_base_s: float = 2.0,
        timeout_s: float = 30.0,
        budget: CallBudgetProtocol | None = None,
    ) -> RagasJudge:
        """Instancia el juez RAGAS completo con cachés en disco y embeddings locales."""
        provider = JudgeProvider(judge_provider)
        judge_model = resolve_judge_model(provider, gen_settings)
        raw_judge_cache = build_judge_cache(
            judge_cache_dir, judge_provider=provider.value, judge_model=judge_model
        )
        judge_cache: CacheInterface = (
            CountingCacheProxy(raw_judge_cache, budget=budget)
            if budget is not None
            else raw_judge_cache
        )
        embed_cache = build_embedding_cache(embed_cache_dir, model_name=embedder.model_name)
        judge_llm = build_ragas_judge_llm(
            provider,
            gen_settings,
            cache=judge_cache,
            model=judge_model,
            timeout_s=timeout_s,
        )
        ragas_embeddings = BgeM3RagasEmbedding(embedder, cache=embed_cache)
        return cls(
            faithfulness_metric=Faithfulness(llm=judge_llm),
            relevancy_metric=AnswerRelevancy(
                llm=judge_llm,
                embeddings=ragas_embeddings,
                strictness=strictness,
            ),
            max_retries=max_retries,
            backoff_base_s=backoff_base_s,
            cache_tracks_budget=budget is not None,
        )

    async def _ascore_with_retry(
        self,
        metric: AsyncScoreMetricProtocol,
        kwargs: Mapping[str, Any],
        *,
        label: str,
    ) -> float | None:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                result = await metric.ascore(**kwargs)
                raw = getattr(result, "value", result)
                score = _clamp_unit_score(raw)
                if score is None:
                    logger.warning("Métrica RAGAS %s devolvió un valor no finito.", label)
                return score
            except Exception as exc:
                last_exc = exc
                if attempt >= self._max_retries or not _is_retryable_judge_error(exc):
                    break
                delay = self._backoff_base_s * (2**attempt)
                logger.warning(
                    "Fallo transitorio en juez RAGAS (%s, intento %d/%d, %s); espera %.1f s.",
                    label,
                    attempt + 1,
                    self._max_retries + 1,
                    type(exc).__name__,
                    delay,
                )
                if delay > 0:
                    await self._sleep_fn(delay)

        logger.warning(
            "Métrica RAGAS omitida (%s) tras agotar reintentos: %s",
            label,
            type(last_exc).__name__ if last_exc is not None else "desconocido",
        )
        return None

    async def score_cases_async(
        self,
        targets: Sequence[JudgeTarget],
        *,
        budget: CallBudgetProtocol | None = None,
    ) -> JudgeScoreOutcome:
        """Evalúa ``Faithfulness`` y ``AnswerRelevancy`` sobre los casos ``answered``."""
        faithfulness_scores: dict[str, float | None] = {}
        relevancy_scores: dict[str, float | None] = {}
        skipped = 0
        errors: list[str] = []

        for target in targets:
            if not target.answer.strip() or not target.contexts:
                faithfulness_scores[target.case_id] = None
                relevancy_scores[target.case_id] = None
                skipped += 2
                continue

            if budget is not None and not budget.can_spend(1):
                budget.mark_exhausted()
                break

            f_score = await self._ascore_with_retry(
                self._faithfulness,
                {
                    "user_input": target.question,
                    "response": target.answer,
                    "retrieved_contexts": target.contexts,
                },
                label=f"{target.case_id}:faithfulness",
            )
            if budget is not None and not self._cache_tracks_budget:
                budget.record_real_calls(1)
            faithfulness_scores[target.case_id] = f_score
            if f_score is None:
                skipped += 1
                errors.append(f"{target.case_id}:faithfulness")

            if budget is not None and not budget.can_spend(1):
                budget.mark_exhausted()
                relevancy_scores[target.case_id] = None
                break

            r_score = await self._ascore_with_retry(
                self._relevancy,
                {
                    "user_input": target.question,
                    "response": target.answer,
                },
                label=f"{target.case_id}:answer_relevancy",
            )
            if budget is not None and not self._cache_tracks_budget:
                budget.record_real_calls(1)
            relevancy_scores[target.case_id] = r_score
            if r_score is None:
                skipped += 1
                errors.append(f"{target.case_id}:answer_relevancy")

        return JudgeScoreOutcome(
            faithfulness=faithfulness_scores,
            answer_relevancy=relevancy_scores,
            skipped_metrics=skipped,
            errors=errors,
        )

    def score_cases(
        self,
        targets: Sequence[JudgeTarget],
        *,
        budget: CallBudgetProtocol | None = None,
    ) -> JudgeScoreOutcome:
        """Versión síncrona de ``score_cases_async`` para el runner."""
        return asyncio.run(self.score_cases_async(targets, budget=budget))
