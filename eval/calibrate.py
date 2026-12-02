"""Calibración exacta de τ en logits y análisis de saturación (Fase 4, T4.5).

Este módulo implementa la calibración binaria del gate de capa 1 (ADR-003 §1,
D7 y D8) exclusivamente sobre los casos ``in_tau_calibration`` del split
``calibration`` (sin adversariales). Nunca escribe en ``eval/config/``.
"""

from __future__ import annotations

import argparse
import itertools
import math
import statistics
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from eval.config import DEFAULT_DATASET_PATH, DEFAULT_REPORTS_DIR, GateSignal
from eval.dataset import DEFAULT_MANIFEST_PATH, dataset_version, load_dataset
from eval.metrics import binary_prf, recall_at_k
from finrag.contracts.eval import EvalCase, EvalCategory
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.indexer import is_scope_variant_collection
from finrag.retrieval.scope import format_embedding_text, load_catalog_titles

INSTABILITY_THRESHOLD_LOGIT: float = 2.0
DEFAULT_CV_FOLDS: int = 5
DEFAULT_CV_SEED: int = 42
DEFAULT_CANDIDATE_TOP_KS: tuple[int, ...] = (10, 15, 20)
DEFAULT_REFERENCE_TOP_K: int = 20
DEFAULT_SATURATION_PROB_THRESHOLD: float = 0.999
DEFAULT_HISTOGRAM_BINS: tuple[float, ...] = (
    -12.0,
    -8.0,
    -4.0,
    -2.0,
    0.0,
    2.0,
    4.0,
    8.0,
    12.0,
)


@dataclass(frozen=True)
class TauSweepResult:
    """Resultado del barrido exacto de τ en logits."""

    tau_logit: float
    f1: float
    precision: float
    recall: float


@dataclass(frozen=True)
class CrossValidationResult:
    """Resultado de la validación cruzada estratificada de τ."""

    tau_logit: float
    fold_taus: list[float]
    fold_f1s: list[float]
    tau_variance: float
    tau_range: float
    unstable: bool
    global_tau_logit: float
    global_f1: float
    mean_fold_f1: float


@dataclass(frozen=True)
class GateSignalSelection:
    """Resultado de la comparación entre ``max`` y ``mean_top2`` en ``calibration``."""

    selected_signal: GateSignal
    max_cv: CrossValidationResult
    mean_top2_cv: CrossValidationResult
    max_calibration_f1: float
    mean_top2_calibration_f1: float


@dataclass(frozen=True)
class TopKSelection:
    """Resultado de la selección de ``top_k_candidates`` sobre contestables."""

    selected_top_k: int
    mean_recall_by_k: dict[int, float]
    reference_k: int


class LogitHistogram(BaseModel):
    """Histograma de logits por clase con bins fijos."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bin_edges: list[float]
    abstain_counts: list[int]
    answer_counts: list[int]


class TauProposal(BaseModel):
    """Propuesta de umbral τ calibrado para un reranker concreto (CA8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reranker: str
    reranker_backend: str
    reranker_slug: str
    tau_logit: float
    tau: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    signal: GateSignal
    top_k: int = Field(ge=1, le=99)
    mean_recall_by_k: dict[int, float] = Field(default_factory=dict)
    recall_by_case_k: dict[str, dict[int, float]] = Field(default_factory=dict)
    fold_f1s: list[float]
    fold_taus: list[float]
    tau_variance: float = Field(ge=0.0, allow_inf_nan=False)
    tau_range: float = Field(ge=0.0, allow_inf_nan=False)
    unstable: bool
    global_tau_logit: float
    global_f1: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    histogram: LogitHistogram
    saturation_rate: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    saturation_rate_abstain: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    saturation_rate_answer: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    dataset_version: str
    git_sha: str
    n_cases: int = Field(ge=1)


def validate_calibration_cases(cases: Sequence[EvalCase]) -> list[EvalCase]:
    """Valida que todos los casos pertenezcan a ``in_tau_calibration`` (CA1)."""
    if not cases:
        raise ValueError("la lista de casos de calibración no puede estar vacía")
    invalid = [c for c in cases if not c.in_tau_calibration]
    if invalid:
        ids = ", ".join(c.case_id for c in invalid)
        raise ValueError(
            "la calibración de τ solo admite casos in_tau_calibration "
            f"(split=calibration y no adversariales); rechazados: {ids}"
        )
    return list(cases)


def filter_calibration_cases(cases: Sequence[EvalCase]) -> list[EvalCase]:
    """Filtra los casos ``in_tau_calibration`` de un dataset completo."""
    filtered = [c for c in cases if c.in_tau_calibration]
    if not filtered:
        raise ValueError("no se encontraron casos in_tau_calibration en el dataset")
    return filtered


def binary_calibration_labels(cases: Sequence[EvalCase]) -> list[bool]:
    """Devuelve etiquetas binarias (``True`` = ``out_of_corpus``) tras validar CA1."""
    validated = validate_calibration_cases(cases)
    return [c.category is EvalCategory.OUT_OF_CORPUS for c in validated]


def compute_signal_from_logits(logits: Sequence[float], signal_type: GateSignal) -> float:
    """Calcula la señal ``max`` o ``mean_top2`` a partir de los logits de ``final`` (CA6)."""
    if not logits:
        return float("-inf")
    if signal_type is GateSignal.MAX:
        return float(max(logits))
    if signal_type is GateSignal.MEAN_TOP2:
        if len(logits) == 1:
            return float(logits[0])
        top2 = sorted((float(x) for x in logits), reverse=True)[:2]
        return (top2[0] + top2[1]) / 2.0
    raise ValueError(f"señal de gate desconocida: {signal_type!r}")


def predict_abstain(signals: Sequence[float], tau_logit: float) -> list[bool]:
    """Predice abstención (``True``) cuando ``signal < tau_logit`` (CA2)."""
    return [float(s) < tau_logit for s in signals]


def candidate_tau_logits(signals: Sequence[float]) -> list[float]:
    """Genera los candidatos exactos a τ en logits: extremos y puntos medios (CA3)."""
    if not signals:
        raise ValueError("signals no puede estar vacío")
    finite_unique = sorted({float(s) for s in signals if math.isfinite(float(s))})
    if not finite_unique:
        return [0.0]
    candidates: list[float] = [finite_unique[0] - 1.0]
    for left, right in itertools.pairwise(finite_unique):
        candidates.append((left + right) / 2.0)
    candidates.append(finite_unique[-1] + 1.0)
    return candidates


def sweep_best_tau_logit(signals: Sequence[float], y_true: Sequence[bool]) -> TauSweepResult:
    """Barre candidatos a τ maximizando Abstention F1; en empate gana el τ más bajo (CA3)."""
    if len(signals) != len(y_true):
        raise ValueError("signals e y_true deben tener la misma longitud")
    if not signals:
        raise ValueError("signals no puede estar vacío")

    candidates = candidate_tau_logits(signals)
    best_result: TauSweepResult | None = None
    for tau_cand in candidates:
        y_pred = predict_abstain(signals, tau_cand)
        metrics = binary_prf(y_true, y_pred)
        if best_result is None or metrics.f1 > best_result.f1:
            best_result = TauSweepResult(
                tau_logit=tau_cand,
                f1=metrics.f1,
                precision=metrics.precision,
                recall=metrics.recall,
            )
    assert best_result is not None
    return best_result


def stratified_kfold_indices(
    y_true: Sequence[bool],
    *,
    n_splits: int = DEFAULT_CV_FOLDS,
    seed: int = DEFAULT_CV_SEED,
) -> list[tuple[list[int], list[int]]]:
    """Genera índices ``(train, val)`` de CV estratificada determinista (CA4)."""
    if n_splits < 2:
        raise ValueError("n_splits debe ser >= 2")
    n_samples = len(y_true)
    if n_samples < n_splits:
        raise ValueError(f"se necesitan al menos {n_splits} muestras; hay {n_samples}")

    pos_indices = [i for i, label in enumerate(y_true) if label]
    neg_indices = [i for i, label in enumerate(y_true) if not label]

    if pos_indices and len(pos_indices) < n_splits:
        raise ValueError(
            f"la clase positiva solo tiene {len(pos_indices)} muestras para {n_splits} folds"
        )
    if neg_indices and len(neg_indices) < n_splits:
        raise ValueError(
            f"la clase negativa solo tiene {len(neg_indices)} muestras para {n_splits} folds"
        )

    rng = np.random.default_rng(seed)
    pos_shuffled = [int(i) for i in rng.permutation(pos_indices)]
    neg_shuffled = [int(i) for i in rng.permutation(neg_indices)]

    folds_val: list[list[int]] = [[] for _ in range(n_splits)]
    for idx, sample_idx in enumerate(pos_shuffled):
        folds_val[idx % n_splits].append(sample_idx)
    for idx, sample_idx in enumerate(neg_shuffled):
        folds_val[idx % n_splits].append(sample_idx)

    splits: list[tuple[list[int], list[int]]] = []
    all_indices = set(range(n_samples))
    for fold_idx in range(n_splits):
        val_set = set(folds_val[fold_idx])
        val_sorted = sorted(val_set)
        train_sorted = sorted(all_indices - val_set)
        splits.append((train_sorted, val_sorted))
    return splits


def cross_validate_tau(
    signals: Sequence[float],
    y_true: Sequence[bool],
    *,
    n_splits: int = DEFAULT_CV_FOLDS,
    seed: int = DEFAULT_CV_SEED,
    instability_threshold: float = INSTABILITY_THRESHOLD_LOGIT,
) -> CrossValidationResult:
    """Ejecuta CV estratificada de 5 folds, mediana, varianza e inestabilidad (CA4)."""
    if len(signals) != len(y_true):
        raise ValueError("signals e y_true deben tener la misma longitud")

    splits = stratified_kfold_indices(y_true, n_splits=n_splits, seed=seed)
    fold_taus: list[float] = []
    fold_f1s: list[float] = []

    for train_idx, val_idx in splits:
        train_signals = [signals[i] for i in train_idx]
        train_y = [y_true[i] for i in train_idx]
        sweep = sweep_best_tau_logit(train_signals, train_y)

        val_signals = [signals[i] for i in val_idx]
        val_y = [y_true[i] for i in val_idx]
        val_metrics = binary_prf(val_y, predict_abstain(val_signals, sweep.tau_logit))

        fold_taus.append(sweep.tau_logit)
        fold_f1s.append(val_metrics.f1)

    tau_median = float(statistics.median(fold_taus))
    tau_variance = float(np.var(np.asarray(fold_taus, dtype=np.float64)))
    tau_range = float(max(fold_taus) - min(fold_taus))
    unstable = tau_range > instability_threshold

    global_sweep = sweep_best_tau_logit(signals, y_true)
    mean_fold_f1 = float(statistics.fmean(fold_f1s))

    return CrossValidationResult(
        tau_logit=tau_median,
        fold_taus=fold_taus,
        fold_f1s=fold_f1s,
        tau_variance=tau_variance,
        tau_range=tau_range,
        unstable=unstable,
        global_tau_logit=global_sweep.tau_logit,
        global_f1=global_sweep.f1,
        mean_fold_f1=mean_fold_f1,
    )


def stable_sigmoid_f64(logit: float) -> float:
    """Sigmoide numéricamente estable en ``float64`` (CA5)."""
    x = float(np.float64(logit))
    if not math.isfinite(x):
        if x > 0:
            return 1.0
        if x < 0:
            return 0.0
        raise ValueError(f"logit no numérico: {logit!r}")
    if x >= 0.0:
        return float(np.float64(1.0) / (np.float64(1.0) + np.exp(np.float64(-x))))
    exp_x = np.exp(np.float64(x))
    return float(exp_x / (np.float64(1.0) + exp_x))


def logit_to_probability_checked(tau_logit: float, signals: Sequence[float]) -> float:
    """Convierte ``tau_logit`` a probabilidad comprobando que no colapsa en ``float64`` (CA5)."""
    tau_prob = stable_sigmoid_f64(tau_logit)
    finite_distinct = sorted(
        {float(s) for s in signals if math.isfinite(float(s)) and float(s) != float(tau_logit)}
    )
    if finite_distinct:
        nearest = min(finite_distinct, key=lambda x: abs(x - float(tau_logit)))
        nearest_prob = stable_sigmoid_f64(nearest)
        if tau_prob == nearest_prob:
            raise ValueError(
                "colapso en float64 al convertir tau_logit a probabilidad: "
                f"sigmoid({tau_logit}) == sigmoid({nearest}) == {tau_prob!r}"
            )
    return tau_prob


def select_gate_signal(
    logits_by_case: Sequence[Sequence[float]],
    y_true: Sequence[bool],
    *,
    n_splits: int = DEFAULT_CV_FOLDS,
    seed: int = DEFAULT_CV_SEED,
    instability_threshold: float = INSTABILITY_THRESHOLD_LOGIT,
) -> GateSignalSelection:
    """Elige entre ``max`` y ``mean_top2`` en ``calibration`` (CA7a)."""
    if len(logits_by_case) != len(y_true):
        raise ValueError("logits_by_case e y_true deben tener la misma longitud")

    max_signals = [compute_signal_from_logits(ls, GateSignal.MAX) for ls in logits_by_case]
    mean_signals = [compute_signal_from_logits(ls, GateSignal.MEAN_TOP2) for ls in logits_by_case]

    max_cv = cross_validate_tau(
        max_signals,
        y_true,
        n_splits=n_splits,
        seed=seed,
        instability_threshold=instability_threshold,
    )
    mean_cv = cross_validate_tau(
        mean_signals,
        y_true,
        n_splits=n_splits,
        seed=seed,
        instability_threshold=instability_threshold,
    )

    max_cal_f1 = binary_prf(y_true, predict_abstain(max_signals, max_cv.tau_logit)).f1
    mean_cal_f1 = binary_prf(y_true, predict_abstain(mean_signals, mean_cv.tau_logit)).f1

    selected = GateSignal.MEAN_TOP2 if mean_cal_f1 > max_cal_f1 else GateSignal.MAX

    return GateSignalSelection(
        selected_signal=selected,
        max_cv=max_cv,
        mean_top2_cv=mean_cv,
        max_calibration_f1=max_cal_f1,
        mean_top2_calibration_f1=mean_cal_f1,
    )


def select_top_k_candidates(
    recall_by_k: Mapping[int, Sequence[float]],
    *,
    candidate_ks: Sequence[int] = DEFAULT_CANDIDATE_TOP_KS,
    reference_k: int = DEFAULT_REFERENCE_TOP_K,
) -> TopKSelection:
    """Elige el menor ``k`` cuya Recall@5 media sea ≥ la de ``reference_k`` (CA7b)."""
    if reference_k not in recall_by_k:
        raise ValueError(f"falta reference_k={reference_k} en recall_by_k")
    mean_by_k: dict[int, float] = {}
    for k in sorted(set(candidate_ks) | {reference_k}):
        if k not in recall_by_k or not recall_by_k[k]:
            raise ValueError(f"faltan valores de Recall@5 para k={k}")
        mean_by_k[k] = float(statistics.fmean(recall_by_k[k]))

    ref_recall = mean_by_k[reference_k]
    selected_k = reference_k
    for k in sorted(candidate_ks):
        if mean_by_k[k] >= ref_recall - 1e-12:
            selected_k = k
            break

    return TopKSelection(
        selected_top_k=selected_k,
        mean_recall_by_k=mean_by_k,
        reference_k=reference_k,
    )


def build_reranker_slug(model_name: str, backend: str) -> str:
    """Construye un slug estable para el fichero de propuesta de τ (CA8)."""
    raw_model = model_name.rstrip("/").split("/")[-1].lower()
    model_slug = "".join(ch if ch.isalnum() or ch in ("-", ".") else "-" for ch in raw_model).strip(
        "-"
    )
    backend_slug = "".join(
        ch if ch.isalnum() or ch in ("-", ".") else "-" for ch in backend.lower()
    ).strip("-")
    if not model_slug or not backend_slug:
        raise ValueError(f"reranker/backend inválido para slug: {model_name!r}, {backend!r}")
    return f"{model_slug}_{backend_slug}"


def compute_logit_histogram(
    signals: Sequence[float],
    y_true: Sequence[bool],
    *,
    bins: Sequence[float] = DEFAULT_HISTOGRAM_BINS,
) -> LogitHistogram:
    """Calcula el histograma de logits por clase binaria con bins fijos (CA8)."""
    if len(signals) != len(y_true):
        raise ValueError("signals e y_true deben tener la misma longitud")
    edges = [float(b) for b in bins]
    if len(edges) < 2 or any(a >= b for a, b in itertools.pairwise(edges)):
        raise ValueError("bins debe tener al menos 2 bordes estrictamente crecientes")

    abstain_vals = [float(s) for s, y in zip(signals, y_true, strict=True) if y]
    answer_vals = [float(s) for s, y in zip(signals, y_true, strict=True) if not y]

    def _bin_counts(values: list[float]) -> list[int]:
        if not values:
            return [0] * (len(edges) - 1)
        clipped = np.clip(
            np.asarray(
                [edges[0] if (math.isinf(v) and v < 0) else v for v in values],
                dtype=np.float64,
            ),
            edges[0],
            edges[-1],
        )
        counts, _ = np.histogram(clipped, bins=np.asarray(edges, dtype=np.float64))
        return [int(c) for c in counts]

    return LogitHistogram(
        bin_edges=edges,
        abstain_counts=_bin_counts(abstain_vals),
        answer_counts=_bin_counts(answer_vals),
    )


def compute_saturation_rate(
    signals: Sequence[float],
    *,
    prob_threshold: float = DEFAULT_SATURATION_PROB_THRESHOLD,
) -> float:
    """Calcula la fracción de señales con ``sigmoid(logit) > prob_threshold`` (CA8)."""
    if not signals:
        return 0.0
    saturated = sum(1 for s in signals if stable_sigmoid_f64(s) > prob_threshold)
    return saturated / len(signals)


def build_tau_proposal(
    *,
    cases: Sequence[EvalCase],
    logits_by_case: Sequence[Sequence[float]],
    recall_by_k: Mapping[int, Sequence[float]] | None,
    reranker_model: str,
    reranker_backend: str,
    dataset_version_str: str,
    git_sha: str,
    default_top_k: int = DEFAULT_REFERENCE_TOP_K,
    n_splits: int = DEFAULT_CV_FOLDS,
    seed: int = DEFAULT_CV_SEED,
) -> TauProposal:
    """Construye la propuesta completa ``TauProposal`` a partir de logits precalculados."""
    validated_cases = validate_calibration_cases(cases)
    if len(validated_cases) != len(logits_by_case):
        raise ValueError("cases y logits_by_case deben tener la misma longitud")

    y_true = binary_calibration_labels(validated_cases)
    signal_sel = select_gate_signal(logits_by_case, y_true, n_splits=n_splits, seed=seed)
    chosen_signal = signal_sel.selected_signal
    chosen_cv = signal_sel.max_cv if chosen_signal is GateSignal.MAX else signal_sel.mean_top2_cv
    chosen_signals = [compute_signal_from_logits(ls, chosen_signal) for ls in logits_by_case]

    tau_prob = logit_to_probability_checked(chosen_cv.tau_logit, chosen_signals)

    mean_recall_by_k: dict[int, float] = {}
    recall_by_case_k: dict[str, dict[int, float]] = {}
    if recall_by_k is not None:
        top_k_sel = select_top_k_candidates(recall_by_k)
        top_k = top_k_sel.selected_top_k
        mean_recall_by_k = top_k_sel.mean_recall_by_k
        answer_cases = [c for c in validated_cases if c.expected_behavior.value == "answer"]
        sorted_ks = sorted(recall_by_k)
        if answer_cases and all(len(recall_by_k[k]) == len(answer_cases) for k in sorted_ks):
            recall_by_case_k = {
                case.case_id: {k: float(recall_by_k[k][idx]) for k in sorted_ks}
                for idx, case in enumerate(answer_cases)
            }
    else:
        top_k = default_top_k

    histogram = compute_logit_histogram(chosen_signals, y_true)
    abstain_signals = [s for s, y in zip(chosen_signals, y_true, strict=True) if y]
    answer_signals = [s for s, y in zip(chosen_signals, y_true, strict=True) if not y]

    return TauProposal(
        reranker=reranker_model,
        reranker_backend=reranker_backend,
        reranker_slug=build_reranker_slug(reranker_model, reranker_backend),
        tau_logit=chosen_cv.tau_logit,
        tau=tau_prob,
        signal=chosen_signal,
        top_k=top_k,
        mean_recall_by_k=mean_recall_by_k,
        recall_by_case_k=recall_by_case_k,
        fold_f1s=chosen_cv.fold_f1s,
        fold_taus=chosen_cv.fold_taus,
        tau_variance=chosen_cv.tau_variance,
        tau_range=chosen_cv.tau_range,
        unstable=chosen_cv.unstable,
        global_tau_logit=chosen_cv.global_tau_logit,
        global_f1=chosen_cv.global_f1,
        histogram=histogram,
        saturation_rate=compute_saturation_rate(chosen_signals),
        saturation_rate_abstain=compute_saturation_rate(abstain_signals),
        saturation_rate_answer=compute_saturation_rate(answer_signals),
        dataset_version=dataset_version_str,
        git_sha=git_sha,
        n_cases=len(validated_cases),
    )


def render_tau_proposal_markdown(proposal: TauProposal) -> str:
    """Renderiza la tabla Markdown de la propuesta de τ (CA8)."""
    unstable_badge = "**SÍ (ESCALAR AL USUARIO)**" if proposal.unstable else "no"
    lines = [
        f"# Propuesta de calibración de τ — `{proposal.reranker}` (`{proposal.reranker_backend}`)",
        "",
        "| Métrica | Valor |",
        "| :--- | :--- |",
        f"| Reranker | `{proposal.reranker}` ({proposal.reranker_backend}) |",
        f"| Señal elegida | `{proposal.signal.value}` |",
        f"| `top_k` candidatos | `{proposal.top_k}` |",
        *(
            [
                "| Recall@5 medio por `top_k` | "
                + " · ".join(
                    f"`k={k}`: {val:.4f}" for k, val in sorted(proposal.mean_recall_by_k.items())
                )
                + " |"
            ]
            if proposal.mean_recall_by_k
            else []
        ),
        f"| `tau_logit` (mediana CV-5) | `{proposal.tau_logit:.6f}` |",
        f"| `tau` (`sigmoid(tau_logit)`) | `{proposal.tau:.6f}` |",
        f"| `tau_logit` global (cordura) | `{proposal.global_tau_logit:.6f}` "
        f"(F1 = {proposal.global_f1:.4f}) |",
        f"| Varianza / Rango τ (folds) | `{proposal.tau_variance:.4f}` / "
        f"`{proposal.tau_range:.4f}` |",
        f"| `unstable` (> {INSTABILITY_THRESHOLD_LOGIT}) | {unstable_badge} |",
        f"| F1 por fold | {', '.join(f'{f:.4f}' for f in proposal.fold_f1s)} |",
        f"| τ por fold (logits) | {', '.join(f'{t:.4f}' for t in proposal.fold_taus)} |",
        f"| Tasa de saturación (> 0.999) | `{proposal.saturation_rate * 100:.1f}%` "
        f"(answer: {proposal.saturation_rate_answer * 100:.1f}%, "
        f"abstain: {proposal.saturation_rate_abstain * 100:.1f}%) |",
        f"| Casos (`in_tau_calibration`) | `{proposal.n_cases}` |",
        f"| `dataset_version` | `{proposal.dataset_version[:16]}…` |",
        f"| `git_sha` | `{proposal.git_sha}` |",
        "",
        "## Histograma de logits por clase",
        "",
        "| Rango de logit | Contestables (`answer`) | Fuera de corpus (`abstain`) |",
        "| :--- | :---: | :---: |",
    ]
    edges = proposal.histogram.bin_edges
    for idx, (ans_cnt, abs_cnt) in enumerate(
        zip(proposal.histogram.answer_counts, proposal.histogram.abstain_counts, strict=True)
    ):
        left, right = edges[idx], edges[idx + 1]
        lines.append(f"| [{left:.1f}, {right:.1f}) | {ans_cnt} | {abs_cnt} |")
    lines.append("")
    return "\n".join(lines)


def write_tau_proposal(
    proposal: TauProposal,
    out_dir: Path = DEFAULT_REPORTS_DIR,
) -> tuple[Path, Path]:
    """Escribe JSON y Markdown en ``out_dir`` prohibiendo escribir en ``eval/config`` (CA8)."""
    resolved = out_dir.resolve()
    forbidden_config_dir = Path("eval/config").resolve()
    if resolved == forbidden_config_dir or forbidden_config_dir in resolved.parents:
        raise ValueError(
            f"prohibido escribir propuestas de calibración en ruta protegida: {out_dir}"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"tau_proposal_{proposal.reranker_slug}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"

    json_path.write_text(proposal.model_dump_json(indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_tau_proposal_markdown(proposal), encoding="utf-8")
    return json_path, md_path


def _resolve_git_sha() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def calibrate_from_retriever(
    *,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    out_dir: Path = DEFAULT_REPORTS_DIR,
    reranker_model: str | None = None,
    reranker_backend: Literal["flag", "transformers", "onnx-int8"] | None = None,
    collection: str | None = None,
    candidate_ks: Sequence[int] = DEFAULT_CANDIDATE_TOP_KS,
    n_splits: int = DEFAULT_CV_FOLDS,
    seed: int = DEFAULT_CV_SEED,
) -> TauProposal:
    """Ejecuta la calibración completa usando el contenedor con modelos y Qdrant."""
    from qdrant_client import QdrantClient

    from finrag.retrieval.embedder import BgeM3Embedder
    from finrag.retrieval.reranker import build_reranker
    from finrag.retrieval.search import HybridSearcher

    all_cases = load_dataset(dataset_path)
    cal_cases = filter_calibration_cases(all_cases)
    ds_ver = dataset_version(dataset_path, manifest_path)
    git_sha = _resolve_git_sha()

    base_settings = RetrievalSettings()
    updates: dict[str, object] = {"top_k_candidates": max(candidate_ks)}
    if reranker_model is not None:
        updates["reranker_model"] = reranker_model
    if reranker_backend is not None:
        updates["reranker_backend"] = reranker_backend
    if collection is not None:
        updates["qdrant_collection_alias"] = collection
        if is_scope_variant_collection(collection):
            updates["index_scope_variant"] = True
    settings = base_settings.model_copy(update=updates)

    reranker = build_reranker(settings)
    reranker.load()

    client = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        timeout=settings.qdrant_timeout_s,
    )
    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    searcher = HybridSearcher(client, embedder, settings)

    logits_by_case: list[list[float]] = []
    recall_by_k: dict[int, list[float]] = {k: [] for k in candidate_ks}
    empty_filters = QueryFilters()
    catalog_titles = load_catalog_titles() if settings.index_scope_variant else None

    for case in cal_cases:
        stage1 = searcher.search(case.question, empty_filters, RetrievalMode.HYBRID_RERANK)
        hits = stage1.hits
        if not hits:
            logits_by_case.append([])
            if case.expected_behavior.value == "answer":
                for k in candidate_ks:
                    recall_by_k[k].append(0.0)
            continue

        passages = [
            format_embedding_text(
                h.chunk,
                scope_variant=settings.index_scope_variant,
                catalog_titles=catalog_titles,
            )
            for h in hits
        ]
        all_logits = reranker.score_logits(case.question, passages)

        # Ordenación idéntica a Retriever.retrieve sobre el total de candidatos (max_k)
        ranked_full = sorted(
            zip(hits, all_logits, strict=True),
            key=lambda item: (
                -item[1],
                item[0].rrf_rank if item[0].rrf_rank is not None else item[0].stage1_rank,
                item[0].chunk.chunk_id,
            ),
        )
        final_logits = [logit for _, logit in ranked_full[: settings.top_k_final]]
        logits_by_case.append(final_logits)

        if case.expected_behavior.value == "answer":
            for k in candidate_ks:
                ranked_k = sorted(
                    zip(hits[:k], all_logits[:k], strict=True),
                    key=lambda item: (
                        -item[1],
                        item[0].rrf_rank if item[0].rrf_rank is not None else item[0].stage1_rank,
                        item[0].chunk.chunk_id,
                    ),
                )
                top5_articles = [h.chunk.article_id for h, _ in ranked_k[: settings.top_k_final]]
                recall_by_k[k].append(recall_at_k(top5_articles, case.gold_article_ids, k=5))

    proposal = build_tau_proposal(
        cases=cal_cases,
        logits_by_case=logits_by_case,
        recall_by_k=recall_by_k,
        reranker_model=settings.reranker_model,
        reranker_backend=settings.reranker_backend,
        dataset_version_str=ds_ver,
        git_sha=git_sha,
        n_splits=n_splits,
        seed=seed,
    )
    write_tau_proposal(proposal, out_dir=out_dir)
    return proposal


def build_arg_parser() -> argparse.ArgumentParser:
    """Construye el parser CLI de ``python -m eval.calibrate``."""
    parser = argparse.ArgumentParser(
        prog="eval.calibrate",
        description="Calibración exacta de τ en logits sobre in_tau_calibration (T4.5).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help=f"Ruta al dataset JSONL (por defecto: {DEFAULT_DATASET_PATH}).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help=f"Ruta al manifest.lock.json (por defecto: {DEFAULT_MANIFEST_PATH}).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Directorio de salida para la propuesta (por defecto: {DEFAULT_REPORTS_DIR}).",
    )
    parser.add_argument(
        "--reranker-model",
        default=None,
        help="Modelo de reranker a calibrar (por defecto: RetrievalSettings.reranker_model).",
    )
    parser.add_argument(
        "--reranker-backend",
        choices=["flag", "transformers", "onnx-int8"],
        default=None,
        help="Backend del reranker (por defecto: RetrievalSettings.reranker_backend).",
    )
    parser.add_argument(
        "--collection",
        default=None,
        help="Nombre de colección o alias Qdrant sobre el que calibrar (sin mover el alias).",
    )
    parser.add_argument(
        "--folds",
        type=int,
        default=DEFAULT_CV_FOLDS,
        help=f"Número de folds estratificados (por defecto: {DEFAULT_CV_FOLDS}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_CV_SEED,
        help=f"Semilla de la CV estratificada (por defecto: {DEFAULT_CV_SEED}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada CLI para ``python -m eval.calibrate``."""
    args = build_arg_parser().parse_args(argv)
    proposal = calibrate_from_retriever(
        dataset_path=args.dataset,
        manifest_path=args.manifest,
        out_dir=args.out,
        reranker_model=args.reranker_model,
        reranker_backend=args.reranker_backend,
        collection=args.collection,
        n_splits=args.folds,
        seed=args.seed,
    )
    print(render_tau_proposal_markdown(proposal), file=sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
