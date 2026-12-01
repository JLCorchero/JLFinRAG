"""Tests de ``normalize_articulo`` y del validador de ``QueryFilters.articulo``."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from finrag.contracts.retrieval import QueryFilters, normalize_articulo


@pytest.mark.parametrize(
    ("raw", "esperado"),
    [
        ("Art. 19", "19"),
        ("artículo 19", "19"),
        (" 19 ", "19"),
        ("19.4", "19"),
        ("19.4.b", "19"),
        ("019", "19"),
        ("Norma 5.ª", "5"),
        ("norma 5ª", "5"),
        ("5°", "5"),
        ("43 Quinquies", "43 quinquies"),
        ("Art. 35 ter", "35 ter"),
        ("43 bis.2", "43 bis"),
        ("12 decies", "12 decies"),
    ],
)
def test_normalize_articulo_casos_validos(raw: str, esperado: str) -> None:
    """Normaliza correctamente prefijos, ordinales, ceros, apartados y sufijos latinos."""
    assert normalize_articulo(raw) == esperado


@pytest.mark.parametrize(
    "raw",
    ["abc", "art.", "19 bisx", "0", "Norma quinta"],
    ids=["no_numerico", "solo_prefijo", "sufijo_invalido", "cero", "ordinal_en_letra"],
)
def test_normalize_articulo_rechaza_invalidos(raw: str) -> None:
    """Lanza ``ValueError`` en español para referencias no normalizables."""
    with pytest.raises(ValueError, match="articulo no válido"):
        normalize_articulo(raw)


@pytest.mark.parametrize(
    ("raw", "esperado"),
    [
        ("Art. 19", "19"),
        ("artículo 19", "19"),
        (" 19 ", "19"),
        ("19.4", "19"),
        ("19.4.b", "19"),
        ("019", "19"),
        ("Norma 5.ª", "5"),
        ("norma 5ª", "5"),
        ("5°", "5"),
        ("43 Quinquies", "43 quinquies"),
        ("Art. 35 ter", "35 ter"),
        ("43 bis.2", "43 bis"),
        ("12 decies", "12 decies"),
    ],
)
def test_query_filters_articulo_se_normaliza(raw: str, esperado: str) -> None:
    """``QueryFilters`` aplica la normalización a ``articulo`` tras el validador base."""
    assert QueryFilters(articulo=raw).articulo == esperado


@pytest.mark.parametrize(
    "raw",
    ["abc", "art.", "19 bisx", "0", "Norma quinta"],
    ids=["no_numerico", "solo_prefijo", "sufijo_invalido", "cero", "ordinal_en_letra"],
)
def test_query_filters_rechaza_articulo_invalidos(raw: str) -> None:
    """``QueryFilters`` convierte los errores de normalización en ``ValidationError``."""
    with pytest.raises(ValidationError) as exc_info:
        QueryFilters(articulo=raw)
    assert exc_info.value.errors()[0]["loc"] == ("articulo",)


@pytest.mark.parametrize("blank", ["", "   "], ids=["vacio", "solo_espacios"])
def test_query_filters_articulo_vacio_sigue_dando_validation_error(blank: str) -> None:
    """Regresión: ``""`` y ``"   "`` siguen rechazándose (no se relaja el contrato)."""
    with pytest.raises(ValidationError) as exc_info:
        QueryFilters(articulo=blank)
    assert exc_info.value.errors()[0]["loc"] == ("articulo",)


def test_query_filters_articulo_none() -> None:
    """``articulo=None`` (valor por defecto) no se toca."""
    assert QueryFilters().articulo is None
