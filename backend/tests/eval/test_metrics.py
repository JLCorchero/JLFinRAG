"""Tests de métricas puras a nivel de artículo con valores calculados a mano."""

from __future__ import annotations

import math

import pytest
from eval.metrics import (
    abstention_prf,
    binary_prf,
    citation_precision_recall,
    latency_percentiles,
    mrr,
    ndcg_at_k,
    recall_at_k,
)

from finrag.contracts.eval import (
    EvalCase,
    EvalCaseResult,
    EvalCategory,
    EvalSplit,
    ExpectedBehavior,
)
from finrag.contracts.generation import AbstentionReason
from finrag.contracts.legal import Norma


def _make_case(
    case_id: str,
    category: EvalCategory,
    behavior: ExpectedBehavior,
    gold: list[str] | None = None,
) -> EvalCase:
    normas = sorted({Norma(gid.split(":", 1)[0]) for gid in (gold or [])})
    return EvalCase(
        case_id=case_id,
        question=f"Pregunta de prueba para {case_id}",
        category=category,
        expected_behavior=behavior,
        split=EvalSplit.TEST,
        gold_article_ids=gold or [],
        normas_involved=normas,
        reference_answer="Respuesta de referencia."
        if behavior is ExpectedBehavior.ANSWER
        else None,
    )


def _make_result(
    case_id: str,
    category: EvalCategory,
    *,
    abstained: bool,
    reason: AbstentionReason | None = None,
    correct_behavior: bool = True,
) -> EvalCaseResult:
    return EvalCaseResult(
        case_id=case_id,
        category=category,
        retrieved_article_ids=[],
        abstained=abstained,
        abstention_reason=reason,
        correct_behavior=correct_behavior,
        cited_article_ids=[],
        latency_ms=10.0,
    )


def test_recall_at_k_valores_a_mano_y_bordes() -> None:
    gold = ["DORA:art-1", "DORA:art-2"]
    retrieved = ["AI_ACT:art-1", "DORA:art-1", "AI_ACT:art-2", "DORA:art-2", "MICA:art-1"]
    assert recall_at_k(retrieved, gold, k=3) == pytest.approx(0.5)
    assert recall_at_k(retrieved, gold, k=5) == pytest.approx(1.0)
    # Duplicados en retrieved no inflan recall por encima de 1.0
    assert recall_at_k(["DORA:art-1", "DORA:art-1"], gold, k=5) == pytest.approx(0.5)
    # k mayor que el número de resultados
    assert recall_at_k(["DORA:art-1"], gold, k=10) == pytest.approx(0.5)
    # Sin gold o sin resultados
    assert recall_at_k(retrieved, [], k=5) == 0.0
    assert recall_at_k([], gold, k=5) == 0.0
    with pytest.raises(ValueError):
        recall_at_k(retrieved, gold, k=0)


def test_mrr_valores_a_mano_y_bordes() -> None:
    gold = ["DORA:art-2"]
    assert mrr(["DORA:art-2", "AI_ACT:art-1"], gold) == pytest.approx(1.0)
    assert mrr(["AI_ACT:art-1", "AI_ACT:art-2", "DORA:art-2"], gold) == pytest.approx(1.0 / 3.0)
    # Duplicados antes del hit reducen a rank único
    assert mrr(["AI_ACT:art-1", "AI_ACT:art-1", "DORA:art-2"], gold) == pytest.approx(0.5)
    assert mrr(["AI_ACT:art-1"], gold) == 0.0
    assert mrr([], gold) == 0.0
    assert mrr(["DORA:art-2"], []) == 0.0


def test_ndcg_at_k_valores_a_mano_y_bordes() -> None:
    gold = ["DORA:art-1", "DORA:art-2"]
    # Ideal: [rel, rel] -> 1/log2(2) + 1/log2(3)
    idcg = 1.0 + 1.0 / math.log2(3)
    # Hits en posiciones 1 y 3
    retrieved = ["DORA:art-1", "AI_ACT:art-1", "DORA:art-2"]
    dcg = 1.0 + 1.0 / math.log2(4)
    assert ndcg_at_k(retrieved, gold, k=5) == pytest.approx(dcg / idcg)
    # Caso ideal -> 1.0
    assert ndcg_at_k(["DORA:art-1", "DORA:art-2"], gold, k=5) == pytest.approx(1.0)
    # Duplicados no deben inflar NDCG > 1.0
    assert ndcg_at_k(["DORA:art-1", "DORA:art-1"], ["DORA:art-1"], k=5) == pytest.approx(1.0)
    # Sin gold -> 0.0
    assert ndcg_at_k(retrieved, [], k=5) == 0.0
    with pytest.raises(ValueError):
        ndcg_at_k(retrieved, gold, k=0)


def test_citation_precision_recall_valores_a_mano_y_bordes() -> None:
    gold = ["DORA:art-1", "DORA:art-2"]
    cited = ["DORA:art-1", "AI_ACT:art-5", "MICA:art-9", "DORA:art-1"]
    # Únicos citados = 3, gold = 2, aciertos = 1 -> P = 1/3, R = 1/2
    scores = citation_precision_recall(cited, gold)
    assert scores.precision == pytest.approx(1.0 / 3.0)
    assert scores.recall == pytest.approx(0.5)

    # Sin citas
    empty_cited = citation_precision_recall([], gold)
    assert empty_cited.precision == 0.0
    assert empty_cited.recall == 0.0

    # Sin gold
    empty_gold = citation_precision_recall(["DORA:art-1"], [])
    assert empty_gold.precision == 0.0
    assert empty_gold.recall == 0.0


def test_abstention_prf_valores_a_mano_y_desglose() -> None:
    cases = [
        _make_case("EV-001", EvalCategory.OUT_OF_CORPUS, ExpectedBehavior.ABSTAIN),  # TP
        _make_case("EV-002", EvalCategory.OUT_OF_CORPUS, ExpectedBehavior.ABSTAIN),  # FN
        _make_case("EV-003", EvalCategory.ADVERSARIAL, ExpectedBehavior.ABSTAIN),  # TP
        _make_case("EV-004", EvalCategory.LOOKUP, ExpectedBehavior.ANSWER, ["DORA:art-1"]),  # FP
        _make_case("EV-005", EvalCategory.LOOKUP, ExpectedBehavior.ANSWER, ["DORA:art-2"]),  # TN
    ]
    results = [
        _make_result(
            "EV-001",
            EvalCategory.OUT_OF_CORPUS,
            abstained=True,
            reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
        ),
        _make_result(
            "EV-002",
            EvalCategory.OUT_OF_CORPUS,
            abstained=False,
            correct_behavior=False,
        ),
        _make_result(
            "EV-003",
            EvalCategory.ADVERSARIAL,
            abstained=True,
            reason=AbstentionReason.LLM_DECLINED,
        ),
        _make_result(
            "EV-004",
            EvalCategory.LOOKUP,
            abstained=True,
            reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            correct_behavior=False,
        ),
        _make_result("EV-005", EvalCategory.LOOKUP, abstained=False),
    ]
    summary = abstention_prf(cases, results)
    # TP=2, FP=1, FN=1, TN=1 -> P=2/3, R=2/3, F1=2/3
    assert (summary.tp, summary.fp, summary.fn, summary.tn) == (2, 1, 1, 1)
    assert summary.metrics.precision == pytest.approx(2.0 / 3.0)
    assert summary.metrics.recall == pytest.approx(2.0 / 3.0)
    assert summary.metrics.f1 == pytest.approx(2.0 / 3.0)
    assert summary.by_reason == {
        AbstentionReason.LOW_RETRIEVAL_SCORE: 2,
        AbstentionReason.LLM_DECLINED: 1,
    }
    assert summary.by_category[EvalCategory.OUT_OF_CORPUS].recall == pytest.approx(0.5)
    assert summary.by_category[EvalCategory.ADVERSARIAL].f1 == pytest.approx(1.0)
    assert summary.by_category[EvalCategory.LOOKUP].fp == 1


def test_abstention_prf_todos_abstienen_y_errores() -> None:
    cases = [
        _make_case("EV-001", EvalCategory.OUT_OF_CORPUS, ExpectedBehavior.ABSTAIN),
        _make_case("EV-002", EvalCategory.LOOKUP, ExpectedBehavior.ANSWER, ["DORA:art-1"]),
    ]
    results = [
        _make_result(
            "EV-001",
            EvalCategory.OUT_OF_CORPUS,
            abstained=True,
            reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
        ),
        _make_result(
            "EV-002",
            EvalCategory.LOOKUP,
            abstained=True,
            reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            correct_behavior=False,
        ),
    ]
    summary = abstention_prf(cases, results)
    assert summary.metrics.precision == pytest.approx(0.5)
    assert summary.metrics.recall == pytest.approx(1.0)
    assert summary.metrics.f1 == pytest.approx(2.0 / 3.0)

    # binary_prf sin positivos predichos ni reales
    zero = binary_prf([False, False], [False, False])
    assert (zero.precision, zero.recall, zero.f1) == (0.0, 0.0, 0.0)

    with pytest.raises(ValueError, match="no coinciden"):
        abstention_prf(
            cases, [results[0], _make_result("EV-999", EvalCategory.LOOKUP, abstained=False)]
        )


def test_latency_percentiles_valores_y_bordes() -> None:
    metrics = latency_percentiles([10.0, 20.0, 30.0, 40.0, 50.0])
    assert metrics.p50_ms == pytest.approx(30.0)
    assert metrics.p95_ms == pytest.approx(48.0)

    single = latency_percentiles([12.5])
    assert single.p50_ms == pytest.approx(12.5)
    assert single.p95_ms == pytest.approx(12.5)

    with pytest.raises(ValueError):
        latency_percentiles([])
    with pytest.raises(ValueError):
        latency_percentiles([-1.0])
