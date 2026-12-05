"""Tests sin red para el adaptador RAGAS v0.4+ (D5, D6, P1-5)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import openai
import pytest
from eval.config import JudgeProvider
from eval.ragas_adapter import (
    BgeM3RagasEmbedding,
    CountingCacheProxy,
    JudgeTarget,
    RagasJudge,
    _is_retryable_judge_error,
    build_judge_cache,
    build_ragas_judge_llm,
)
from pydantic import SecretStr
from ragas.cache import DiskCacheBackend
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.metrics.collections import AnswerRelevancy, Faithfulness
from tests.retrieval.fakes import FakeEmbedder

from finrag.generation.config import GenerationSettings
from finrag.generation.providers import OPENROUTER_BASE_URL


def test_bge_m3_ragas_embedding_sync_async_y_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """El adaptador ``BaseRagasEmbedding`` funciona sin ``OPENAI_API_KEY`` y usa caché."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    calls = 0

    class _CountingEmbedder(FakeEmbedder):
        def encode_query(self, text: str):  # type: ignore[override]
            nonlocal calls
            calls += 1
            return super().encode_query(text)

    cache = DiskCacheBackend(cache_dir=str(tmp_path / "embed_cache"))
    adapter = BgeM3RagasEmbedding(_CountingEmbedder(dim=16), cache=cache)
    assert isinstance(adapter, BaseRagasEmbedding)

    vec1 = adapter.embed_text("incidente grave TIC")
    vec2 = adapter.embed_text("incidente grave TIC")
    assert len(vec1) == 16
    assert vec1 == vec2
    assert calls == 1

    batch = adapter.embed_texts(["incidente grave TIC", "copias de seguridad"])
    assert len(batch) == 2
    assert calls == 2

    async_vec = asyncio.run(adapter.aembed_text("consulta asíncrona"))
    assert len(async_vec) == 16
    assert calls == 3


def test_ragas_adapter_nunca_instancia_openai_por_defecto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Ni Gemini ni OpenRouter ni embeddings instan nunca el cliente OpenAI por defecto (P1-5)."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def _forbidden_default_openai(self: Any, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe instanciarse openai.OpenAI por defecto")

    orig_async_init = openai.AsyncOpenAI.__init__
    async_calls: list[dict[str, Any]] = []

    def _spy_async_init(self: Any, *args: Any, **kwargs: Any) -> None:
        assert not args, "AsyncOpenAI no debe invocarse sin parámetros explícitos"
        assert kwargs.get("base_url") == OPENROUTER_BASE_URL
        assert kwargs.get("api_key") == "or-test-key"
        async_calls.append(dict(kwargs))
        orig_async_init(self, *args, **kwargs)

    monkeypatch.setattr(openai.OpenAI, "__init__", _forbidden_default_openai)
    monkeypatch.setattr(openai.AsyncOpenAI, "__init__", _spy_async_init)

    gen_settings = GenerationSettings(
        gemini_api_key=SecretStr("gem-test-key"),
        openrouter_api_key=SecretStr("or-test-key"),
        llm_primary="gemini-3.8-flash",
        openrouter_model="baidu/ernie-5.5-flash-preview:free",
        _env_file=None,
    )

    gemini_cache = build_judge_cache(
        tmp_path / "judge_cache", judge_provider="gemini", judge_model="gemini-3.8-flash"
    )
    gemini_llm = build_ragas_judge_llm(
        JudgeProvider.GEMINI, gen_settings, cache=gemini_cache, timeout_s=15.0
    )
    assert gemini_llm.provider == "google"
    assert async_calls == []

    or_cache = build_judge_cache(
        tmp_path / "judge_cache",
        judge_provider="openrouter",
        judge_model="baidu/ernie-5.5-flash-preview:free",
    )
    or_llm = build_ragas_judge_llm(
        JudgeProvider.OPENROUTER, gen_settings, cache=or_cache, timeout_s=15.0
    )
    assert or_llm.provider == "openai"
    assert len(async_calls) == 1

    ragas_emb = BgeM3RagasEmbedding(FakeEmbedder(dim=16))
    faith = Faithfulness(llm=gemini_llm)
    relev = AnswerRelevancy(llm=gemini_llm, embeddings=ragas_emb, strictness=2)
    assert faith.name == "faithfulness"
    assert relev.name == "answer_relevancy"


def test_ragas_judge_reintentos_backoff_y_omision_controlada() -> None:
    """El juez reintenta con backoff exponencial en errores transitorios y omite si persisten."""
    sleep_delays: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        sleep_delays.append(delay)

    class _FlakyMetric:
        def __init__(self, fail_times: int, value: float) -> None:
            self.fail_times = fail_times
            self.value = value
            self.calls = 0

        async def ascore(self, **kwargs: Any) -> Any:
            self.calls += 1
            if self.calls <= self.fail_times:
                raise TimeoutError("timeout simulado")
            return type("_Res", (), {"value": self.value})()

    faith_metric = _FlakyMetric(fail_times=2, value=0.85)
    rel_metric = _FlakyMetric(fail_times=5, value=0.9)  # agota reintentos

    judge = RagasJudge(
        faithfulness_metric=faith_metric,
        relevancy_metric=rel_metric,
        max_retries=3,
        backoff_base_s=1.5,
        sleep_fn=_fake_sleep,
    )
    outcome = judge.score_cases(
        [
            JudgeTarget(
                case_id="LK-001",
                question="¿Qué exige DORA?",
                answer="Exige informar incidentes graves [C1].",
                contexts=["DORA Art. 19: notificación de incidentes graves."],
            )
        ]
    )

    assert outcome.faithfulness["LK-001"] == pytest.approx(0.85)
    assert outcome.answer_relevancy["LK-001"] is None
    assert outcome.skipped_metrics == 1
    assert outcome.errors == ["LK-001:answer_relevancy"]
    # 2 reintentos para faithfulness (1.5, 3.0) + 3 reintentos para relevancy (1.5, 3.0, 6.0)
    assert sleep_delays == [1.5, 3.0, 1.5, 3.0, 6.0]


def test_counting_cache_proxy_descuenta_solo_misses(tmp_path: Path) -> None:
    """``CountingCacheProxy`` solo registra presupuesto en fallos de caché."""
    from eval.run import CallBudget

    budget = CallBudget(limit=5)
    inner = DiskCacheBackend(cache_dir=str(tmp_path / "c"))
    proxy = CountingCacheProxy(inner, budget=budget)

    assert not proxy.has_key("k1")
    proxy.set("k1", 0.9)
    assert proxy.has_key("k1")
    assert proxy.get("k1") == 0.9
    assert proxy.misses == 1
    assert proxy.hits == 1
    assert budget.used == 1


def test_is_retryable_judge_error_no_reintenta_config_ni_4xx() -> None:
    """Errores de configuración o 4xx no se reintentan; 503/429 sí."""
    from google.genai import errors as genai_errors
    from instructor.core.exceptions import ConfigurationError

    assert _is_retryable_judge_error(ConfigurationError("falta jsonref")) is False
    assert _is_retryable_judge_error(ValueError("campo vacío")) is False
    err_400 = genai_errors.ClientError(400, {"error": {"message": "bad request"}})
    assert _is_retryable_judge_error(err_400) is False
    err_503 = genai_errors.ServerError(503, {"error": {"message": "unavailable"}})
    assert _is_retryable_judge_error(err_503) is True
