"""Tests sin red para el juez Anthropic (Claude Haiku 5.5) en RAGAS (T4.7b, CA7)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import anthropic
import openai
import pytest
from eval.config import (
    EvalRunConfig,
    JudgeProvider,
    resolve_judge_provider,
    sanitize_cache_segment,
)
from eval.ragas_adapter import RagasJudge, build_ragas_judge_llm, resolve_judge_model
from eval.run import CallBudget, build_parser, run_evaluation
from pydantic import BaseModel, SecretStr
from tests.eval.test_run import _default_fake_retriever, _FakeChain, _FakeJudge, _make_cases
from tests.retrieval.fakes import FakeEmbedder

from finrag.contracts.eval import EvalSplit
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.config import GenerationSettings


def test_ca7_judge_provider_anthropic_cli_y_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """CA7: ``JudgeProvider.ANTHROPIC``, ``--judge anthropic`` y ``EVAL_ANTHROPIC_JUDGE_MODEL``."""
    monkeypatch.delenv("EVAL_ANTHROPIC_JUDGE_MODEL", raising=False)
    assert JudgeProvider.ANTHROPIC == "anthropic"

    args = build_parser().parse_args(
        ["--split", "test", "--mode", "hybrid_rerank", "--judge", "anthropic"]
    )
    assert args.judge == "anthropic"

    gen_settings = GenerationSettings(_env_file=None)
    assert resolve_judge_model(JudgeProvider.ANTHROPIC, gen_settings) == "claude-haiku-5-5"

    monkeypatch.setenv("EVAL_ANTHROPIC_JUDGE_MODEL", "claude-haiku-5-5-20260101")
    assert resolve_judge_model(JudgeProvider.ANTHROPIC, gen_settings) == "claude-haiku-5-5-20260101"


def test_ca7_anthropic_sin_clave_error_claro_sin_llamadas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA7 (negativo): sin ``ANTHROPIC_API_KEY`` falla con ``ValueError`` sin instanciar cliente."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    def _forbidden_client(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe instanciarse ningún cliente Anthropic sin clave")

    monkeypatch.setattr(anthropic.Anthropic, "__init__", _forbidden_client)
    monkeypatch.setattr(anthropic.AsyncAnthropic, "__init__", _forbidden_client)

    gen_settings = GenerationSettings(_env_file=None)
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        build_ragas_judge_llm(JudgeProvider.ANTHROPIC, gen_settings, timeout_s=10.0)


def test_ca7_anthropic_usa_async_client_sin_reintentos_sdk_con_cache_y_presupuesto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA7: ``AsyncAnthropic`` con ``max_retries=0``, caché aislada y presupuesto."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("EVAL_ANTHROPIC_JUDGE_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test-key")

    def _forbidden_sync(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe instanciarse cliente síncrono ni OpenAI")

    orig_async_init = anthropic.AsyncAnthropic.__init__
    async_calls: list[dict[str, Any]] = []

    def _spy_async_init(self: Any, *args: Any, **kwargs: Any) -> None:
        assert not args
        async_calls.append(dict(kwargs))
        orig_async_init(self, *args, **kwargs)

    monkeypatch.setattr(anthropic.Anthropic, "__init__", _forbidden_sync)
    monkeypatch.setattr(openai.OpenAI, "__init__", _forbidden_sync)
    monkeypatch.setattr(anthropic.AsyncAnthropic, "__init__", _spy_async_init)

    gen_settings = GenerationSettings(_env_file=None)
    budget = CallBudget(limit=10)
    judge_cache_dir = tmp_path / "judge_cache"
    embed_cache_dir = tmp_path / "embed_cache"

    judge = RagasJudge.from_settings(
        judge_provider=JudgeProvider.ANTHROPIC,
        gen_settings=gen_settings,
        embedder=FakeEmbedder(dim=16),
        judge_cache_dir=judge_cache_dir,
        embed_cache_dir=embed_cache_dir,
        budget=budget,
    )

    assert isinstance(judge, RagasJudge)
    assert len(async_calls) == 1
    assert async_calls[0].get("api_key") == "ant-test-key"
    assert async_calls[0].get("max_retries") == 0

    expected_cache = judge_cache_dir / "anthropic" / sanitize_cache_segment("claude-haiku-5-5")
    assert expected_cache.is_dir()


def test_ca7_anthropic_no_envia_temperature_top_p_ni_top_k(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA7: Haiku 5.5 no admite ``temperature``, ``top_p`` ni ``top_k`` en la petición."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test-key")
    captured_kwargs: list[dict[str, Any]] = []

    class _DummyScore(BaseModel):
        score: float

    async def _fake_create(self: Any, *args: Any, **kwargs: Any) -> Any:
        captured_kwargs.append(dict(kwargs))
        return anthropic.types.Message(
            id="msg_1",
            type="message",
            role="assistant",
            model="claude-haiku-5-5",
            stop_reason="end_turn",
            content=[anthropic.types.TextBlock(type="text", text='{"score": 1.0}')],
            usage=anthropic.types.Usage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr(anthropic.resources.messages.AsyncMessages, "create", _fake_create)

    gen_settings = GenerationSettings(_env_file=None)
    llm = build_ragas_judge_llm(JudgeProvider.ANTHROPIC, gen_settings, timeout_s=10.0)
    result = asyncio.run(llm.agenerate("Evalúa esto.", _DummyScore))

    assert result.score == pytest.approx(1.0)
    assert len(captured_kwargs) == 1
    sent = captured_kwargs[0]
    assert "temperature" not in sent
    assert "top_p" not in sent
    assert "top_k" not in sent


def test_ca7_informe_registra_judge_provider_anthropic_y_modelo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA7: ``EvalReport``, Markdown y regla juez != generador con ``anthropic``."""
    monkeypatch.delenv("EVAL_ANTHROPIC_JUDGE_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test-key")

    chosen, _msg = resolve_judge_provider(
        requested_judge=JudgeProvider.ANTHROPIC,
        generator_provider="groq",
        retrieval_only=False,
        no_judge=False,
        gemini_available=False,
        openrouter_available=False,
        anthropic_available=True,
    )
    assert chosen is JudgeProvider.ANTHROPIC

    cases = _make_cases()
    result = run_evaluation(
        EvalRunConfig(
            split=EvalSplit.TEST,
            mode=RetrievalMode.HYBRID_RERANK,
            tau=0.5,
            generator_provider="groq",
            judge_provider=JudgeProvider.ANTHROPIC,
            out_dir=tmp_path,
            validate_distribution=False,
            bootstrap_n=20,
        ),
        cases=cases,
        retriever=_default_fake_retriever(),
        chain=_FakeChain(),
        judge=_FakeJudge(),
        gen_settings=GenerationSettings(
            groq_api_key=SecretStr("g"),
            groq_model="openai/gpt-oss-20b",
            _env_file=None,
        ),
    )

    assert result.report.judge_provider == "anthropic"
    assert result.report.judge_llm_model == "claude-haiku-5-5"
    assert "anthropic/claude-haiku-5-5" in result.markdown_table
