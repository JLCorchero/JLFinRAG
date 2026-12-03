"""Tests unitarios para ``finrag.contracts.eval``."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from finrag.contracts.eval import (
    AbstentionMetrics,
    CaseId,
    EvalCaseResult,
    EvalCategory,
    EvalReport,
    EvalSplit,
    ExpectedBehavior,
    GenerationMetrics,
    GoldArticleId,
    LatencyMetrics,
    MetricCI,
    RetrievalMetrics,
)
from finrag.contracts.generation import AbstentionReason
from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import RetrievalMode

from .factories import make_eval_case, make_eval_report


def test_eval_case_answer_requires_gold_and_reference() -> None:
    """Exige ``gold_article_ids`` y ``reference_answer`` en casos contestables."""
    valid = make_eval_case()
    assert valid.expected_behavior is ExpectedBehavior.ANSWER

    with pytest.raises(ValidationError):
        make_eval_case(gold_article_ids=[])

    with pytest.raises(ValidationError):
        make_eval_case(reference_answer=None)


@pytest.mark.parametrize(
    "blank_answer",
    ["", "   "],
    ids=["vacio", "solo_espacios"],
)
def test_eval_case_rejects_blank_reference_answer(blank_answer: str) -> None:
    """Rechaza cadenas vacías o de solo espacios en ``EvalCase.reference_answer``."""
    with pytest.raises(ValidationError) as exc_info:
        make_eval_case(reference_answer=blank_answer)
    assert exc_info.value.errors()[0]["loc"] == ("reference_answer",)


def test_eval_case_abstain_and_out_of_corpus_rules() -> None:
    """Valida restricciones de casos de abstención y categoría ``out_of_corpus``."""
    valid_abstain = make_eval_case(expected_behavior=ExpectedBehavior.ABSTAIN)
    assert valid_abstain.gold_article_ids == []

    with pytest.raises(ValidationError):
        make_eval_case(
            expected_behavior=ExpectedBehavior.ABSTAIN,
            gold_article_ids=["DORA:art-19"],
        )

    with pytest.raises(ValidationError):
        make_eval_case(
            category=EvalCategory.OUT_OF_CORPUS,
            expected_behavior=ExpectedBehavior.ANSWER,
        )


def test_eval_case_multi_norma_requires_at_least_two_distinct_normas() -> None:
    """Exige al menos dos normas distintas en ``normas_involved`` y ``gold_article_ids``."""
    valid = make_eval_case(
        category=EvalCategory.MULTI_NORMA,
        normas_involved=[Norma.DORA, Norma.AI_ACT],
        gold_article_ids=["DORA:art-19", "AI_ACT:art-6"],
    )
    assert len(set(valid.normas_involved)) == 2

    with pytest.raises(ValidationError):
        make_eval_case(category=EvalCategory.MULTI_NORMA, normas_involved=[Norma.DORA])

    with pytest.raises(ValidationError):
        make_eval_case(
            category=EvalCategory.MULTI_NORMA,
            normas_involved=[Norma.DORA, Norma.DORA],
        )

    # Dos normas en normas_involved, pero gold_article_ids solo cubre una.
    with pytest.raises(ValidationError):
        make_eval_case(
            category=EvalCategory.MULTI_NORMA,
            normas_involved=[Norma.DORA, Norma.AI_ACT],
            gold_article_ids=["DORA:art-19"],
        )


def test_eval_case_gold_article_ids_pattern_norma_and_calibration_split() -> None:
    """Valida patrón, prefijo ``Norma``, ``normas_involved`` e ``in_tau_calibration``."""
    for bad_gid in ("dora:art-19", "DORA:art:19", "DORA", "UNKNOWN:art-1"):
        with pytest.raises(ValidationError):
            make_eval_case(gold_article_ids=[bad_gid])

    # Prefijo de gold_article_ids ausente de normas_involved.
    with pytest.raises(ValidationError):
        make_eval_case(
            gold_article_ids=["DORA:art-19"],
            normas_involved=[Norma.MICA],
        )

    cal_lookup = make_eval_case(split=EvalSplit.CALIBRATION, category=EvalCategory.LOOKUP)
    assert cal_lookup.in_tau_calibration is True

    cal_ooc = make_eval_case(
        split=EvalSplit.CALIBRATION,
        category=EvalCategory.OUT_OF_CORPUS,
        expected_behavior=ExpectedBehavior.ABSTAIN,
    )
    assert cal_ooc.in_tau_calibration is True

    cal_adv = make_eval_case(
        split=EvalSplit.CALIBRATION,
        category=EvalCategory.ADVERSARIAL,
        expected_behavior=ExpectedBehavior.ABSTAIN,
    )
    assert cal_adv.in_tau_calibration is False

    test_lookup = make_eval_case(split=EvalSplit.TEST, category=EvalCategory.LOOKUP)
    assert test_lookup.in_tau_calibration is False


@pytest.mark.parametrize(
    "good_id",
    ["AI-001", "DOR-012", "DORA-999"],
    ids=["dos_letras", "tres_letras", "cuatro_letras"],
)
def test_eval_case_id_accepts_valid_pattern(good_id: str) -> None:
    """Acepta identificadores ``case_id`` con 2-4 mayúsculas seguidas de 3 dígitos."""
    case = make_eval_case(case_id=good_id)
    assert case.case_id == good_id


@pytest.mark.parametrize(
    "bad_id",
    ["dora-1", "DORA-1", "A-001", "TOOLONG-001", "DORA_001"],
    ids=["minusculas", "un_digito", "una_letra", "prefijo_largo", "guion_bajo"],
)
def test_eval_case_id_rejects_invalid_pattern(bad_id: str) -> None:
    """Rechaza identificadores ``case_id`` fuera del patrón ``^[A-Z]{2,4}-\\d{3}$``."""
    with pytest.raises(ValidationError) as exc_info:
        make_eval_case(case_id=bad_id)
    assert exc_info.value.errors()[0]["loc"] == ("case_id",)


def test_latency_metrics_p95_must_be_ge_p50() -> None:
    """Exige que ``p95_ms`` sea mayor o igual que ``p50_ms``."""
    equal = LatencyMetrics(p50_ms=100.0, p95_ms=100.0)
    assert equal.p95_ms == equal.p50_ms

    with pytest.raises(ValidationError):
        LatencyMetrics(p50_ms=150.0, p95_ms=149.9)


@pytest.mark.parametrize(
    "bad_ratio",
    [-0.01, 1.01],
    ids=["negativo", "mayor_que_uno"],
)
def test_ratio_fields_reject_out_of_range_values(bad_ratio: float) -> None:
    """Rechaza valores de ``Ratio`` fuera del intervalo ``[0.0, 1.0]``."""
    with pytest.raises(ValidationError):
        RetrievalMetrics(recall_at_5=bad_ratio, mrr=0.5, ndcg_at_5=0.5)

    with pytest.raises(ValidationError):
        GenerationMetrics(
            faithfulness=bad_ratio,
            answer_relevancy=0.5,
            citation_precision=0.5,
            citation_recall=0.5,
        )

    with pytest.raises(ValidationError):
        AbstentionMetrics(precision=0.5, recall=0.5, f1=bad_ratio)


def test_ratio_fields_accept_boundary_values() -> None:
    """Acepta los extremos ``0.0`` y ``1.0`` en campos ``Ratio``."""
    metrics = RetrievalMetrics(recall_at_5=0.0, mrr=1.0, ndcg_at_5=0.5)
    assert metrics.recall_at_5 == 0.0
    assert metrics.mrr == 1.0


def test_eval_report_invariants() -> None:
    """Comprueba invariantes de ``EvalReport``: casos, reranker, juez ≠ generador y round-trip."""
    report = make_eval_report()
    assert report.n_cases == len(report.per_case)

    with pytest.raises(ValidationError):
        make_eval_report(n_cases=2)

    with pytest.raises(ValidationError):
        make_eval_report(mode=RetrievalMode.HYBRID_RERANK, tau=None)

    with pytest.raises(ValidationError):
        make_eval_report(mode=RetrievalMode.HYBRID_RERANK, reranker_model=None)

    dense_report = make_eval_report(mode=RetrievalMode.DENSE, tau=None, reranker_model=None)
    assert dense_report.tau is None
    hybrid_report = make_eval_report(mode=RetrievalMode.HYBRID, tau=None, reranker_model=None)
    assert hybrid_report.reranker_model is None

    # Regresión P2-N2: DENSE y HYBRID rechazan tau o reranker_model no nulos.
    for mode_without_rerank in (RetrievalMode.DENSE, RetrievalMode.HYBRID):
        with pytest.raises(ValidationError):
            make_eval_report(mode=mode_without_rerank, tau=0.5, reranker_model=None)
        with pytest.raises(ValidationError):
            make_eval_report(
                mode=mode_without_rerank,
                tau=None,
                reranker_model="BAAI/bge-reranker-v2-m3",
            )

    # case_id duplicados en per_case.
    dup_case = EvalCaseResult(
        case_id="DORA-001",
        category=EvalCategory.LOOKUP,
        retrieved_article_ids=["DORA:art-19"],
        abstained=False,
        abstention_reason=None,
        correct_behavior=True,
        cited_article_ids=["DORA:art-19"],
        latency_ms=100.0,
    )
    with pytest.raises(ValidationError):
        make_eval_report(n_cases=2, per_case=[dup_case, dup_case])

    # Métricas RAGAS requieren judge_provider != generator_provider (case-insensitive) y modelo.
    with pytest.raises(ValidationError):
        make_eval_report(judge_provider=None)

    with pytest.raises(ValidationError):
        make_eval_report(judge_llm_model=None)

    with pytest.raises(ValidationError):
        make_eval_report(
            generation=GenerationMetrics(
                faithfulness=None,
                answer_relevancy=0.9,
                citation_precision=1.0,
                citation_recall=0.9,
            ),
            judge_llm_model=None,
        )

    with pytest.raises(ValidationError):
        make_eval_report(
            generator_provider="groq",
            judge_provider="groq",
            llm_model="openai/gpt-oss-20b",
            judge_llm_model="openai/gpt-oss-20b",
        )

    with pytest.raises(ValidationError):
        make_eval_report(
            generator_provider="Groq",
            judge_provider="groq",
            llm_model="openai/gpt-oss-20b",
            judge_llm_model="OpenAI/gpt-oss-20b",
        )

    # Sin faithfulness ni answer_relevancy no exige judge_provider ni judge_llm_model.
    no_ragas = make_eval_report(
        generation=GenerationMetrics(
            faithfulness=None,
            answer_relevancy=None,
            citation_precision=1.0,
            citation_recall=0.9,
        ),
        judge_provider=None,
        judge_llm_model=None,
    )
    assert no_ragas.judge_provider is None
    assert no_ragas.judge_llm_model is None

    # Round-trip JSON completo.
    restored = EvalReport.model_validate_json(report.model_dump_json())
    assert restored == report


def test_eval_report_mismo_proveedor_mismo_modelo_rechazado() -> None:
    """Mismo proveedor y mismo modelo de juez y generador se rechaza nombrando ambos modelos."""
    with pytest.raises(ValidationError) as exc_info:
        make_eval_report(
            generator_provider="groq",
            judge_provider="groq",
            llm_model="openai/gpt-oss-20b",
            judge_llm_model="OpenAI/gpt-oss-20b",
        )
    msg = str(exc_info.value)
    assert "openai/gpt-oss-20b" in msg
    assert "OpenAI/gpt-oss-20b" in msg


def test_eval_report_mismo_proveedor_distinto_modelo_valido() -> None:
    """Mismo proveedor con distinto modelo de juez y generador es válido."""
    report = make_eval_report(
        generator_provider="groq",
        judge_provider="groq",
        llm_model="openai/gpt-oss-20b",
        judge_llm_model="qwen/qwen3.8-27b",
    )
    assert report.judge_provider == "groq"
    assert report.judge_llm_model == "qwen/qwen3.8-27b"


def test_eval_report_mismo_proveedor_sin_llm_model_rechazado() -> None:
    """Mismo proveedor con ``llm_model=None`` se sigue rechazando."""
    with pytest.raises(ValidationError):
        make_eval_report(
            generator_provider="groq",
            judge_provider="groq",
            llm_model=None,
            judge_llm_model="qwen/qwen3.8-27b",
        )


def test_eval_case_result_and_metric_ci_invariants() -> None:
    """Valida consistencia de abstención en ``EvalCaseResult`` y límites en ``MetricCI``."""
    abstained_ok = EvalCaseResult(
        case_id="OOC-001",
        category=EvalCategory.OUT_OF_CORPUS,
        retrieved_article_ids=[],
        abstained=True,
        abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
        correct_behavior=True,
        cited_article_ids=[],
        max_rerank_score=0.25,
        latency_ms=55.0,
    )
    assert abstained_ok.abstained is True

    with pytest.raises(ValidationError):
        EvalCaseResult(
            case_id="OOC-001",
            category=EvalCategory.OUT_OF_CORPUS,
            retrieved_article_ids=[],
            abstained=True,
            abstention_reason=None,
            correct_behavior=True,
            latency_ms=55.0,
        )

    with pytest.raises(ValidationError):
        EvalCaseResult(
            case_id="DORA-001",
            category=EvalCategory.LOOKUP,
            retrieved_article_ids=["DORA:art-19"],
            abstained=False,
            abstention_reason=AbstentionReason.LLM_DECLINED,
            correct_behavior=False,
            latency_ms=55.0,
        )

    with pytest.raises(ValidationError):
        EvalCaseResult(
            case_id="OOC-001",
            category=EvalCategory.OUT_OF_CORPUS,
            retrieved_article_ids=["DORA:art-19"],
            abstained=True,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            correct_behavior=False,
            cited_article_ids=["DORA:art-19"],
            latency_ms=55.0,
        )

    # Regresión P2-N2: case_id y article_ids en EvalCaseResult siguen CaseId y GoldArticleId.
    assert CaseId is not None and GoldArticleId is not None
    with pytest.raises(ValidationError) as bad_case_exc:
        EvalCaseResult(
            case_id="dora-1",
            category=EvalCategory.LOOKUP,
            retrieved_article_ids=["DORA:art-19"],
            abstained=False,
            correct_behavior=True,
            latency_ms=55.0,
        )
    assert bad_case_exc.value.errors()[0]["loc"] == ("case_id",)

    with pytest.raises(ValidationError):
        EvalCaseResult(
            case_id="DORA-001",
            category=EvalCategory.LOOKUP,
            retrieved_article_ids=["dora:art-19"],
            abstained=False,
            correct_behavior=True,
            latency_ms=55.0,
        )

    with pytest.raises(ValidationError):
        EvalCaseResult(
            case_id="DORA-001",
            category=EvalCategory.LOOKUP,
            retrieved_article_ids=["DORA:art-19"],
            abstained=False,
            correct_behavior=True,
            cited_article_ids=["DORA:art:19"],
            latency_ms=55.0,
        )

    ci = MetricCI(low=0.8, high=0.9)
    assert ci.low <= ci.high
    with pytest.raises(ValidationError):
        MetricCI(low=0.95, high=0.85)


@pytest.mark.parametrize(
    "bad_float",
    [math.nan, math.inf, -math.inf],
    ids=["nan", "inf_positivo", "inf_negativo"],
)
def test_eval_floats_reject_nan_and_inf(bad_float: float) -> None:
    """Rechaza ``NaN`` e infinitos en métricas, latencias e intervalos de confianza."""
    with pytest.raises(ValidationError):
        RetrievalMetrics(recall_at_5=bad_float, mrr=0.5, ndcg_at_5=0.5)
    with pytest.raises(ValidationError):
        LatencyMetrics(p50_ms=bad_float, p95_ms=10.0)
    with pytest.raises(ValidationError):
        LatencyMetrics(p50_ms=10.0, p95_ms=bad_float)
    with pytest.raises(ValidationError):
        MetricCI(low=bad_float, high=0.9)
    with pytest.raises(ValidationError):
        MetricCI(low=0.1, high=bad_float)
    with pytest.raises(ValidationError):
        make_eval_report(tau=bad_float)
