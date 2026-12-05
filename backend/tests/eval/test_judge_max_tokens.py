"""Tests sin red para el tope de salida propio del juez y ``ragas_skipped`` (T4.7c)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from eval.config import EvalJudgeSettings, EvalRunConfig, JudgeProvider
from eval.ragas_adapter import JudgeScoreOutcome, build_ragas_judge_llm
from eval.run import run_evaluation
from pydantic import SecretStr, ValidationError
from tests.eval.test_run import _default_fake_retriever, _FakeChain, _make_cases

from finrag.contracts.eval import EvalSplit
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.config import GenerationSettings


def test_ca1_eval_judge_settings_max_output_tokens_default_env_y_validacion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA1: ``judge_max_output_tokens`` por defecto 8192, configurable por env y ``gt=0``."""
    monkeypatch.delenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", raising=False)
    settings_default = EvalJudgeSettings(_env_file=None)
    assert settings_default.judge_max_output_tokens == 8192

    monkeypatch.setenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", "4096")
    settings_env = EvalJudgeSettings(_env_file=None)
    assert settings_env.judge_max_output_tokens == 4096

    for invalid in ("0", "-10"):
        monkeypatch.setenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", invalid)
        with pytest.raises(ValidationError):
            EvalJudgeSettings(_env_file=None)


def test_ca1_cuatro_jueces_usan_judge_max_output_tokens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA1: Anthropic, Groq, Gemini y OpenRouter usan ``judge_max_output_tokens``."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test")
    monkeypatch.setenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", "12345")
    monkeypatch.chdir(tmp_path)

    captured: list[tuple[str, dict[str, Any]]] = []

    def _spy_llm_factory(model: str, **kwargs: Any) -> Any:
        captured.append((str(kwargs.get("provider")), dict(kwargs)))
        return object()

    monkeypatch.setattr("eval.ragas_adapter.llm_factory", _spy_llm_factory)

    gen_settings = GenerationSettings(
        gemini_api_key=SecretStr("gem-test"),
        groq_api_key=SecretStr("groq-test"),
        openrouter_api_key=SecretStr("or-test"),
        llm_max_output_tokens=512,
        _env_file=None,
    )

    for provider in (
        JudgeProvider.ANTHROPIC,
        JudgeProvider.GROQ,
        JudgeProvider.GEMINI,
        JudgeProvider.OPENROUTER,
    ):
        build_ragas_judge_llm(provider, gen_settings, timeout_s=10.0)

    assert len(captured) == 4
    for prov_name, kw in captured:
        assert kw.get("max_tokens") == 12345, f"{prov_name} no usó judge_max_output_tokens"


def test_ca2_llm_max_output_tokens_y_judge_max_output_tokens_independientes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA2: ``LLM_MAX_OUTPUT_TOKENS`` y ``EVAL_JUDGE_MAX_OUTPUT_TOKENS`` no se pisan."""
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "256")
    monkeypatch.delenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", raising=False)
    gen_low = GenerationSettings(_env_file=None)
    judge_default = EvalJudgeSettings(_env_file=None)
    assert gen_low.llm_max_output_tokens == 256
    assert judge_default.judge_max_output_tokens == 8192

    monkeypatch.delenv("LLM_MAX_OUTPUT_TOKENS", raising=False)
    monkeypatch.setenv("EVAL_JUDGE_MAX_OUTPUT_TOKENS", "16384")
    gen_default = GenerationSettings(_env_file=None)
    judge_high = EvalJudgeSettings(_env_file=None)
    assert gen_default.llm_max_output_tokens == 3072
    assert judge_high.judge_max_output_tokens == 16384


def test_ca3_metrica_omitida_por_salida_incompleta_se_registra_en_informe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA3 (negativo): omisión de métrica RAGAS queda contada en ``ragas_skipped`` en Markdown."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test")

    class _PartialSkipJudge:
        def score_cases(
            self, targets: Sequence[Any], *, budget: Any | None = None
        ) -> JudgeScoreOutcome:
            return JudgeScoreOutcome(
                faithfulness={t.case_id: None for t in targets},
                answer_relevancy={t.case_id: 0.85 for t in targets},
                skipped_metrics=len(targets),
                errors=[f"{t.case_id}:faithfulness" for t in targets],
            )

    cases = _make_cases()[:1]  # LK-001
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
        judge=_PartialSkipJudge(),
        gen_settings=GenerationSettings(groq_api_key=SecretStr("g"), _env_file=None),
    )

    assert result.judge_skipped_metrics == 1
    assert "ragas_skipped" in result.markdown_table
    assert "LK-001:faithfulness" in result.markdown_table
