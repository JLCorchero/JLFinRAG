"""Tests sin red para el juez Groq en RAGAS y la regla juez != generador (T4.7b)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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
from pydantic import SecretStr
from tests.eval.test_run import _default_fake_retriever, _FakeChain, _FakeJudge, _make_cases
from tests.retrieval.fakes import FakeEmbedder

from finrag.contracts.eval import EvalSplit
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.config import GenerationSettings
from finrag.generation.providers import GROQ_BASE_URL


def test_ca1_judge_provider_groq_cli_y_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """CA1: ``JudgeProvider.GROQ``, ``--judge groq`` y ``EVAL_GROQ_JUDGE_MODEL``."""
    monkeypatch.delenv("EVAL_GROQ_JUDGE_MODEL", raising=False)
    assert JudgeProvider.GROQ == "groq"

    args = build_parser().parse_args(
        ["--split", "test", "--mode", "hybrid_rerank", "--judge", "groq"]
    )
    assert args.judge == "groq"

    gen_settings = GenerationSettings(groq_api_key=SecretStr("groq-key"), _env_file=None)
    assert resolve_judge_model(JudgeProvider.GROQ, gen_settings) == "qwen/qwen3.8-27b"

    monkeypatch.setenv("EVAL_GROQ_JUDGE_MODEL", "qwen/qwen3-32b")
    assert resolve_judge_model(JudgeProvider.GROQ, gen_settings) == "qwen/qwen3-32b"


def test_ca1_groq_sin_clave_error_claro_sin_llamadas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA1 (negativo): sin ``GROQ_API_KEY`` falla con ``ValueError`` sin instanciar cliente."""

    def _forbidden_openai(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe instanciarse ningún cliente OpenAI sin clave")

    monkeypatch.setattr(openai.OpenAI, "__init__", _forbidden_openai)
    monkeypatch.setattr(openai.AsyncOpenAI, "__init__", _forbidden_openai)

    gen_settings = GenerationSettings(groq_api_key=None, _env_file=None)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        build_ragas_judge_llm(JudgeProvider.GROQ, gen_settings, timeout_s=10.0)


def test_ca2_groq_usa_async_openai_sin_reintentos_sdk_con_cache_y_presupuesto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA2: ``AsyncOpenAI`` con ``GROQ_BASE_URL``, ``max_retries=0``, caché y presupuesto."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("EVAL_GROQ_JUDGE_MODEL", raising=False)

    def _forbidden_default_openai(self: Any, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe instanciarse openai.OpenAI por defecto")

    orig_async_init = openai.AsyncOpenAI.__init__
    async_calls: list[dict[str, Any]] = []

    def _spy_async_init(self: Any, *args: Any, **kwargs: Any) -> None:
        assert not args
        async_calls.append(dict(kwargs))
        orig_async_init(self, *args, **kwargs)

    monkeypatch.setattr(openai.OpenAI, "__init__", _forbidden_default_openai)
    monkeypatch.setattr(openai.AsyncOpenAI, "__init__", _spy_async_init)

    gen_settings = GenerationSettings(
        groq_api_key=SecretStr("groq-test-key"),
        groq_model="openai/gpt-oss-20b",
        _env_file=None,
    )
    budget = CallBudget(limit=10)
    judge_cache_dir = tmp_path / "judge_cache"
    embed_cache_dir = tmp_path / "embed_cache"

    judge = RagasJudge.from_settings(
        judge_provider=JudgeProvider.GROQ,
        gen_settings=gen_settings,
        embedder=FakeEmbedder(dim=16),
        judge_cache_dir=judge_cache_dir,
        embed_cache_dir=embed_cache_dir,
        budget=budget,
    )

    assert isinstance(judge, RagasJudge)
    assert len(async_calls) == 1
    call_kwargs = async_calls[0]
    assert call_kwargs.get("base_url") == GROQ_BASE_URL
    assert call_kwargs.get("api_key") == "groq-test-key"
    assert call_kwargs.get("max_retries") == 0

    expected_cache = judge_cache_dir / "groq" / sanitize_cache_segment("qwen/qwen3.8-27b")
    assert expected_cache.is_dir()


def test_ca3_juez_igual_al_generador_lanza_error_antes_de_evaluar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA3 (negativo): si el modelo juez coincide con ``GROQ_MODEL``, falla antes de evaluar."""
    monkeypatch.setenv("EVAL_GROQ_JUDGE_MODEL", "openai/gpt-oss-20b")

    class _FailIfCalledRetriever:
        def retrieve(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("No debe invocar el retriever si juez == generador")

    cases = _make_cases()[:1]
    with pytest.raises(ValueError, match="openai/gpt-oss-20b"):
        run_evaluation(
            EvalRunConfig(
                split=EvalSplit.TEST,
                mode=RetrievalMode.HYBRID_RERANK,
                tau=0.5,
                generator_provider="groq",
                judge_provider=JudgeProvider.GROQ,
                out_dir=tmp_path,
                validate_distribution=False,
                bootstrap_n=20,
            ),
            cases=cases,
            retriever=_FailIfCalledRetriever(),  # type: ignore[arg-type]
            chain=_FakeChain(),
            judge=_FakeJudge(),
            gen_settings=GenerationSettings(
                groq_api_key=SecretStr("g"),
                groq_model="openai/gpt-oss-20b",
                _env_file=None,
            ),
        )


def test_ca3_mismo_proveedor_distinto_modelo_permitido() -> None:
    """CA3: mismo proveedor (``groq``) con distinto modelo de juez está permitido."""
    chosen, _msg = resolve_judge_provider(
        requested_judge=JudgeProvider.GROQ,
        generator_provider="groq",
        retrieval_only=False,
        no_judge=False,
        gemini_available=False,
        openrouter_available=False,
        groq_available=True,
    )
    assert chosen is JudgeProvider.GROQ


def test_ca4_informe_registra_judge_provider_groq_y_modelo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA4: ``EvalReport`` y la tabla Markdown registran ``judge_provider='groq'`` y el modelo."""
    monkeypatch.delenv("EVAL_GROQ_JUDGE_MODEL", raising=False)
    cases = _make_cases()
    result = run_evaluation(
        EvalRunConfig(
            split=EvalSplit.TEST,
            mode=RetrievalMode.HYBRID_RERANK,
            tau=0.5,
            generator_provider="groq",
            judge_provider=JudgeProvider.GROQ,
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

    assert result.report.judge_provider == "groq"
    assert result.report.judge_llm_model == "qwen/qwen3.8-27b"
    assert "groq/qwen/qwen3.8-27b" in result.markdown_table
