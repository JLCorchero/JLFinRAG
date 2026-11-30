"""Tests unitarios para ``finrag.contracts.eval``."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from finrag.contracts.eval import (
    AbstentionMetrics,
    EvalCategory,
    ExpectedBehavior,
    GenerationMetrics,
    LatencyMetrics,
    RetrievalMetrics,
)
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
    """Exige al menos dos normas distintas en casos ``multi_norma``."""
    valid = make_eval_case(
        category=EvalCategory.MULTI_NORMA,
        normas_involved=[Norma.DORA, Norma.AI_ACT],
    )
    assert len(set(valid.normas_involved)) == 2

    with pytest.raises(ValidationError):
        make_eval_case(category=EvalCategory.MULTI_NORMA, normas_involved=[Norma.DORA])

    with pytest.raises(ValidationError):
        make_eval_case(
            category=EvalCategory.MULTI_NORMA,
            normas_involved=[Norma.DORA, Norma.DORA],
        )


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
    """Comprueba la consistencia de ``n_cases`` y la exigencia de ``tau`` en ``hybrid_rerank``."""
    report = make_eval_report()
    assert report.n_cases == len(report.per_case)

    with pytest.raises(ValidationError):
        make_eval_report(n_cases=2)

    with pytest.raises(ValidationError):
        make_eval_report(mode=RetrievalMode.HYBRID_RERANK, tau=None)

    dense_report = make_eval_report(mode=RetrievalMode.DENSE, tau=None, reranker_model=None)
    assert dense_report.tau is None
