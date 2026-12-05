"""Tests sin red para fallos deterministas de generación en ``eval.run`` (T4.8b)."""

from __future__ import annotations

from pathlib import Path

import pytest
from eval.config import EvalRunConfig
from eval.run import FinalReportRejectedError, run_evaluation
from tests.contracts.factories import make_eval_report
from tests.eval.test_run import _make_trace

from finrag.contracts.api import QueryRequest
from finrag.contracts.eval import (
    EvalCase,
    EvalCategory,
    EvalReport,
    EvalSplit,
    ExpectedBehavior,
)
from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    Citation,
    Claim,
    FinRAGResponse,
    GenerationTrace,
    ProviderAttempt,
    ProviderOutcome,
    VerificationResult,
)
from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.config import GenerationSettings


def _make_80_cases() -> list[EvalCase]:
    cases: list[EvalCase] = []
    for idx in range(80):
        split = EvalSplit.CALIBRATION if idx < 24 else EvalSplit.TEST
        cases.append(
            EvalCase(
                case_id=f"LK-{idx + 1:03d}",
                question=f"Consulta normativa {idx + 1} sobre DORA.",
                category=EvalCategory.LOOKUP,
                expected_behavior=ExpectedBehavior.ANSWER,
                split=split,
                gold_article_ids=["DORA:art-19"],
                normas_involved=[Norma.DORA],
                reference_answer="Respuesta de referencia.",
            )
        )
    return cases


class _ScriptedEngine:
    def __init__(self, fail_query_substr: str, fail_outcome: ProviderOutcome) -> None:
        self._fail_substr = fail_query_substr
        self._fail_outcome = fail_outcome

    def answer(self, request: QueryRequest) -> FinRAGResponse:
        trace = _make_trace(
            request.query,
            mode=request.mode,
            tau=0.5,
            scores=[0.9],
            article_specs=[(Norma.DORA, "art-19", "19")],
        )
        if self._fail_substr in request.query:
            return FinRAGResponse(
                request_id="req-fail",
                query=request.query,
                status=AnswerStatus.ABSTAINED,
                answer=ABSTENTION_MESSAGE,
                claims=[],
                citations=[],
                abstention_reason=AbstentionReason.PROVIDER_ERROR,
                retrieval_trace=trace,
                verification=None,
                generation=GenerationTrace(
                    llm_ms=10.0,
                    verify_ms=None,
                    prompt_version="v1",
                    attempts=[
                        ProviderAttempt(
                            provider="groq",
                            model="openai/gpt-oss-20b",
                            outcome=self._fail_outcome,
                            latency_ms=10.0,
                            http_status=400
                            if self._fail_outcome
                            in (ProviderOutcome.INVALID_JSON, ProviderOutcome.NON_RETRYABLE_ERROR)
                            else 429,
                        )
                    ],
                ),
                llm_provider=None,
                llm_model=None,
                latency_ms=25.0,
            )

        chunk = trace.final[0].chunk
        return FinRAGResponse(
            request_id="req-ok",
            query=request.query,
            status=AnswerStatus.ANSWERED,
            answer="Respuesta verificada. [C1]",
            claims=[Claim(text="Respuesta verificada.", citation_ids=["C1"])],
            citations=[
                Citation(
                    citation_id="C1",
                    chunk_id=chunk.chunk_id,
                    label=chunk.citation_label,
                    text=chunk.text,
                    url_oficial=chunk.url_oficial,
                )
            ],
            abstention_reason=None,
            retrieval_trace=trace,
            verification=VerificationResult(passed=True),
            generation=GenerationTrace(
                llm_ms=10.0,
                verify_ms=1.0,
                prompt_version="v1",
                attempts=[
                    ProviderAttempt(
                        provider="groq",
                        model="openai/gpt-oss-20b",
                        outcome=ProviderOutcome.OK,
                        latency_ms=10.0,
                        http_status=200,
                    )
                ],
            ),
            llm_provider="groq",
            llm_model="openai/gpt-oss-20b",
            latency_ms=25.0,
        )


def test_ca2_contract_eval_report_deterministic_generation_failures() -> None:
    """CA2: ``EvalReport`` tiene ``deterministic_generation_failures`` opcional ([] por defecto)."""
    default_report = make_eval_report()
    assert default_report.deterministic_generation_failures == []

    with_det = make_eval_report(deterministic_generation_failures=["MN-004"])
    assert with_det.deterministic_generation_failures == ["MN-004"]
    reloaded = EvalReport.model_validate_json(with_det.model_dump_json())
    assert reloaded.deterministic_generation_failures == ["MN-004"]


def test_ca3_informe_solo_fallos_deterministas_es_final_y_los_declara(tmp_path: Path) -> None:
    """CA2/CA3: un fallo determinista (``invalid_json``) permite informe FINAL y se declara."""
    cases = _make_80_cases()
    engine = _ScriptedEngine("normativa 25 ", ProviderOutcome.INVALID_JSON)

    result = run_evaluation(
        EvalRunConfig(
            split=EvalSplit.TEST,
            mode=RetrievalMode.HYBRID_RERANK,
            tau=0.5,
            no_judge=True,
            out_dir=tmp_path,
            validate_distribution=False,
            require_final=True,
            bootstrap_n=20,
        ),
        cases=cases,
        engine=engine,
        gen_settings=GenerationSettings(_env_file=None),
    )

    assert result.is_final is True
    assert result.report.deterministic_generation_failures == ["LK-025"]
    assert "deterministic_generation_failures" in result.markdown_table
    assert "LK-025" in result.markdown_table


def test_ca3_informe_con_429_sigue_siendo_no_final(tmp_path: Path) -> None:
    """CA2/CA3 (negativo): un 429 transitorio sigue impidiendo un informe FINAL."""
    cases = _make_80_cases()
    engine = _ScriptedEngine("normativa 25 ", ProviderOutcome.RETRYABLE_ERROR)

    with pytest.raises(FinalReportRejectedError):
        run_evaluation(
            EvalRunConfig(
                split=EvalSplit.TEST,
                mode=RetrievalMode.HYBRID_RERANK,
                tau=0.5,
                no_judge=True,
                out_dir=tmp_path,
                validate_distribution=False,
                require_final=True,
                bootstrap_n=20,
            ),
            cases=cases,
            engine=engine,
            gen_settings=GenerationSettings(_env_file=None),
        )
