"""Intervalos de confianza por bootstrap determinista (ADR-003 §5, T4.1)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

from finrag.contracts.eval import MetricCI


def _default_mean(sample: Sequence[float]) -> float:
    return sum(sample) / len(sample)


def bootstrap_ci(
    values: Sequence[float],
    stat: Callable[[Sequence[float]], float] | None = None,
    *,
    n: int = 1000,
    seed: int = 42,
    confidence: float = 0.95,
) -> MetricCI:
    """Calcula el intervalo de confianza bootstrap (por defecto IC95, 1000 remuestreos)."""
    if not values:
        raise ValueError("values no puede estar vacío")
    if n < 1:
        raise ValueError("n debe ser >= 1")
    if not (0.0 < confidence < 1.0):
        raise ValueError("confidence debe estar en (0, 1)")

    arr = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError("values no puede contener NaN ni infinitos")

    rng = np.random.default_rng(seed)
    size = len(arr)
    stat_fn = _default_mean if stat is None else stat

    estimates = np.empty(n, dtype=float)
    for i in range(n):
        indices = rng.integers(0, size, size=size)
        sample = arr[indices]
        if stat is None:
            estimates[i] = float(np.mean(sample))
        else:
            estimates[i] = float(stat_fn(sample.tolist()))

    alpha = 1.0 - confidence
    low, high = np.percentile(estimates, [100.0 * alpha / 2.0, 100.0 * (1.0 - alpha / 2.0)])
    return MetricCI(low=float(low), high=float(high))
