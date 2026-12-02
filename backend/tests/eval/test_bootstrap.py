"""Tests del cálculo de intervalos de confianza por bootstrap (eval/bootstrap.py)."""

from __future__ import annotations

import statistics

import pytest
from eval.bootstrap import bootstrap_ci


def test_bootstrap_determinista_con_semilla() -> None:
    values = [0.2, 0.4, 0.6, 0.8, 1.0, 0.5, 0.7]
    ci_a = bootstrap_ci(values, n=1000, seed=123)
    ci_b = bootstrap_ci(values, n=1000, seed=123)
    assert ci_a == ci_b
    assert ci_a.low <= statistics.fmean(values) <= ci_a.high


def test_bootstrap_valores_constantes_y_unico() -> None:
    const = bootstrap_ci([0.75, 0.75, 0.75, 0.75], n=200, seed=7)
    assert const.low == pytest.approx(0.75)
    assert const.high == pytest.approx(0.75)

    single = bootstrap_ci([0.5], n=100, seed=7)
    assert single.low == pytest.approx(0.5)
    assert single.high == pytest.approx(0.5)


def test_bootstrap_estadistico_personalizado() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 100.0]
    ci = bootstrap_ci(values, stat=statistics.median, n=500, seed=42)
    assert 1.0 <= ci.low <= ci.high <= 100.0


def test_bootstrap_rechaza_entradas_invalidas() -> None:
    with pytest.raises(ValueError):
        bootstrap_ci([])
    with pytest.raises(ValueError):
        bootstrap_ci([1.0, 2.0], n=0)
    with pytest.raises(ValueError):
        bootstrap_ci([1.0, 2.0], confidence=1.0)
    with pytest.raises(ValueError):
        bootstrap_ci([1.0, float("nan")])
