"""Tests unitarios de ``bench`` (percentiles y parseo de argumentos, sin modelos) — T2.8."""

from __future__ import annotations

import pytest

from finrag.retrieval.__main__ import build_parser, percentile


def test_percentile_calculo_y_validaciones() -> None:
    """Calcula p50/p95 por interpolación lineal y valida entradas inválidas."""
    valores = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentile(valores, 0) == pytest.approx(10.0)
    assert percentile(valores, 50) == pytest.approx(30.0)
    assert percentile(valores, 95) == pytest.approx(48.0)
    assert percentile(valores, 100) == pytest.approx(50.0)

    assert percentile([7.5], 95) == pytest.approx(7.5)

    with pytest.raises(ValueError, match="vacía"):
        percentile([], 50)
    with pytest.raises(ValueError, match="percentil"):
        percentile([1.0], 101)


def test_bench_parse_args_por_defecto_y_personalizados() -> None:
    """Verifica el parseo de argumentos de ``bench``."""
    parser = build_parser()

    args_def = parser.parse_args(["bench"])
    assert args_def.comando == "bench"
    assert args_def.device == "cpu"
    assert args_def.threads is None
    assert args_def.repeat == 3
    assert args_def.rerank_max_length == 640
    assert args_def.tau == 0.0
    assert args_def.json is False

    args_custom = parser.parse_args(
        [
            "bench",
            "--device",
            "cpu",
            "--threads",
            "2",
            "--repeat",
            "5",
            "--rerank-max-length",
            "640",
            "--tau",
            "0.25",
            "--json",
        ]
    )
    assert args_custom.threads == 2
    assert args_custom.repeat == 5
    assert args_custom.rerank_max_length == 640
    assert args_custom.tau == 0.25
    assert args_custom.json is True
