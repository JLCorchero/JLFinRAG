"""Métricas puras de evaluación a nivel de artículo (ADR-003 §5, T4.1)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from finrag.contracts.eval import (
    AbstentionMetrics,
    EvalCase,
    EvalCaseResult,
    EvalCategory,
    ExpectedBehavior,
    LatencyMetrics,
)
from finrag.contracts.generation import AbstentionReason


@dataclass(frozen=True)
class CitationScores:
    """Precisión y exhaustividad de citas a nivel de artículo para un caso."""

    precision: float
    recall: float


@dataclass(frozen=True)
class AbstentionCategoryStats:
    """Desglose de abstención para una categoría del dataset."""

    total: int
    expected_abstain: int
    predicted_abstain: int
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True)
class AbstentionSummary:
    """Resumen completo de abstención con desglose por motivo y por categoría."""

    metrics: AbstentionMetrics
    tp: int
    fp: int
    fn: int
    tn: int
    by_reason: dict[AbstentionReason, int]
    by_category: dict[EvalCategory, AbstentionCategoryStats]


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(items))


def recall_at_k(
    retrieved_article_ids: Sequence[str],
    gold_article_ids: Sequence[str],
    k: int = 5,
) -> float:
    """Fracción de ``gold_article_ids`` presentes en el top-k único de recuperados."""
    if k < 1:
        raise ValueError("k debe ser >= 1")
    gold = set(gold_article_ids)
    if not gold:
        return 0.0
    top_k = _dedupe_preserve_order(retrieved_article_ids)[:k]
    hits = sum(1 for aid in top_k if aid in gold)
    return hits / len(gold)


def mrr(
    retrieved_article_ids: Sequence[str],
    gold_article_ids: Sequence[str],
) -> float:
    """Reciprocal Rank del primer artículo gold en la lista recuperada."""
    gold = set(gold_article_ids)
    if not gold:
        return 0.0
    for rank, aid in enumerate(_dedupe_preserve_order(retrieved_article_ids), start=1):
        if aid in gold:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    retrieved_article_ids: Sequence[str],
    gold_article_ids: Sequence[str],
    k: int = 5,
) -> float:
    """NDCG@k con relevancia binaria a nivel de artículo."""
    if k < 1:
        raise ValueError("k debe ser >= 1")
    gold = set(gold_article_ids)
    if not gold:
        return 0.0
    top_k = _dedupe_preserve_order(retrieved_article_ids)[:k]
    dcg = sum(1.0 / math.log2(rank + 1) for rank, aid in enumerate(top_k, start=1) if aid in gold)
    ideal_hits = min(len(gold), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    if idcg == 0.0:
        return 0.0
    return dcg / idcg


def citation_precision_recall(
    cited_article_ids: Sequence[str],
    gold_article_ids: Sequence[str],
) -> CitationScores:
    """Calcula Citation Precision y Citation Recall a nivel de artículo."""
    cited = set(cited_article_ids)
    gold = set(gold_article_ids)
    hits = len(cited & gold)
    precision = hits / len(cited) if cited else 0.0
    recall = hits / len(gold) if gold else 0.0
    return CitationScores(precision=precision, recall=recall)


def _compute_prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def binary_prf(y_true: Sequence[bool], y_pred: Sequence[bool]) -> AbstentionMetrics:
    """Calcula Precision/Recall/F1 binarios (clase positiva = ``True``)."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true e y_pred deben tener la misma longitud")
    tp = fp = fn = 0
    for truth, pred in zip(y_true, y_pred, strict=True):
        if truth and pred:
            tp += 1
        elif not truth and pred:
            fp += 1
        elif truth and not pred:
            fn += 1
    precision, recall, f1 = _compute_prf(tp, fp, fn)
    return AbstentionMetrics(precision=precision, recall=recall, f1=f1)


def abstention_prf(
    cases: Sequence[EvalCase],
    results: Sequence[EvalCaseResult],
) -> AbstentionSummary:
    """Evalúa abstención (clase positiva = debía abstenerse) con desglose por motivo y categoría."""
    if len(cases) != len(results):
        raise ValueError("cases y results deben tener el mismo número de elementos")

    case_by_id = {case.case_id: case for case in cases}
    result_by_id = {res.case_id: res for res in results}
    if set(case_by_id) != set(result_by_id):
        raise ValueError("los case_id de cases y results no coinciden")

    tp = fp = fn = tn = 0
    reason_counts: Counter[AbstentionReason] = Counter()
    cat_counts: dict[EvalCategory, list[int]] = {}  # [total, exp_abs, pred_abs, tp, fp, fn, tn]

    for case_id, case in case_by_id.items():
        res = result_by_id[case_id]
        expected_abstain = case.expected_behavior is ExpectedBehavior.ABSTAIN
        predicted_abstain = res.abstained

        bucket = cat_counts.setdefault(case.category, [0, 0, 0, 0, 0, 0, 0])
        bucket[0] += 1
        if expected_abstain:
            bucket[1] += 1
        if predicted_abstain:
            bucket[2] += 1
            if res.abstention_reason is not None:
                reason_counts[res.abstention_reason] += 1

        if expected_abstain and predicted_abstain:
            tp += 1
            bucket[3] += 1
        elif not expected_abstain and predicted_abstain:
            fp += 1
            bucket[4] += 1
        elif expected_abstain and not predicted_abstain:
            fn += 1
            bucket[5] += 1
        else:
            tn += 1
            bucket[6] += 1

    precision, recall, f1 = _compute_prf(tp, fp, fn)
    by_category: dict[EvalCategory, AbstentionCategoryStats] = {}
    for category, (total, exp_abs, pred_abs, c_tp, c_fp, c_fn, c_tn) in cat_counts.items():
        c_prec, c_rec, c_f1 = _compute_prf(c_tp, c_fp, c_fn)
        by_category[category] = AbstentionCategoryStats(
            total=total,
            expected_abstain=exp_abs,
            predicted_abstain=pred_abs,
            tp=c_tp,
            fp=c_fp,
            fn=c_fn,
            tn=c_tn,
            precision=c_prec,
            recall=c_rec,
            f1=c_f1,
        )

    return AbstentionSummary(
        metrics=AbstentionMetrics(precision=precision, recall=recall, f1=f1),
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        by_reason=dict(reason_counts),
        by_category=by_category,
    )


def latency_percentiles(latencies_ms: Sequence[float]) -> LatencyMetrics:
    """Calcula percentiles P50 y P95 de latencia en milisegundos."""
    if not latencies_ms:
        raise ValueError("latencies_ms no puede estar vacío")
    for val in latencies_ms:
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"latencia inválida: {val}")
    p50, p95 = np.percentile(np.asarray(latencies_ms, dtype=float), [50.0, 95.0])
    return LatencyMetrics(p50_ms=float(p50), p95_ms=float(p95))
