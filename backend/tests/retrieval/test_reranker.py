"""Tests del reranker ``bge-reranker-v2-m3`` y su doble ``FakeReranker`` — T2.6."""

from __future__ import annotations

import numpy as np
import pytest

from finrag.retrieval.reranker import BgeReranker
from tests.retrieval.fakes import FakeReranker


def test_fake_reranker_rango_y_estabilidad() -> None:
    """``FakeReranker`` devuelve puntuaciones deterministas en ``[0, 1]``."""
    reranker = FakeReranker()
    query = "notificación incidentes graves"
    passages = [
        "Notificación de incidentes graves relacionados con las TIC.",
        "Custodia de fondos de clientes.",
    ]

    scores_1 = reranker.score(query, passages)
    scores_2 = reranker.score(query, passages)

    assert scores_1 == scores_2
    assert len(scores_1) == 2
    assert all(0.0 <= s <= 1.0 for s in scores_1)
    assert scores_1[0] > scores_1[1]


def test_fake_reranker_lista_vacia_y_consulta_sin_palabras() -> None:
    """Lista vacía devuelve ``[]``; consulta sin palabras devuelve ceros."""
    reranker = FakeReranker()
    assert reranker.score("incidentes", []) == []
    assert reranker.score("???", ["texto uno", "texto dos"]) == [0.0, 0.0]


def test_bge_reranker_lista_vacia_sin_cargar_modelo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con lista vacía, ``BgeReranker.score`` devuelve ``[]`` sin llamar a ``_load``."""
    reranker = BgeReranker()

    def _no_cargar() -> None:
        raise AssertionError("No debería cargar el modelo con lista vacía")

    monkeypatch.setattr(reranker, "_load", _no_cargar)
    assert reranker.score("consulta", []) == []


@pytest.mark.parametrize("scalar", [0.73, np.float32(0.7)])
def test_bge_reranker_un_pasaje_normaliza_escalar(
    monkeypatch: pytest.MonkeyPatch,
    scalar: float | np.float32,
) -> None:
    """Un único pasaje con un ``FlagReranker`` simulado que devuelve escalar → lista de 1."""
    reranker = BgeReranker()
    recibido: dict[str, object] = {}

    class _StubFlagReranker:
        def compute_score(
            self, pairs: list[list[str]], *, normalize: bool = False
        ) -> float | np.float32:
            recibido["pairs"] = pairs
            recibido["normalize"] = normalize
            return scalar

    monkeypatch.setattr(reranker, "_load", lambda: _StubFlagReranker())

    scores = reranker.score("consulta", ["pasaje único"])
    assert scores == [float(scalar)]
    assert recibido["pairs"] == [["consulta", "pasaje único"]]
    assert recibido["normalize"] is True


@pytest.mark.parametrize("bad_score", [float("nan"), float("inf"), -0.01, 1.01])
def test_bge_reranker_rechaza_puntuacion_invalida(
    monkeypatch: pytest.MonkeyPatch,
    bad_score: float,
) -> None:
    """Valores no finitos o fuera de ``[0, 1]`` lanzan ``RuntimeError``."""
    reranker = BgeReranker()

    class _BadFlagReranker:
        def compute_score(self, pairs: list[list[str]], *, normalize: bool = False) -> list[float]:
            return [bad_score]

    monkeypatch.setattr(reranker, "_load", lambda: _BadFlagReranker())

    with pytest.raises(RuntimeError, match="inválida"):
        reranker.score("consulta", ["pasaje"])


def test_bge_reranker_count_overlength_solo_tokenizer(monkeypatch: pytest.MonkeyPatch) -> None:
    """``count_overlength`` usa solo el tokenizer y respeta ``max_length``."""
    reranker = BgeReranker(max_length=6)

    def _no_cargar_modelo() -> None:
        raise AssertionError("count_overlength no debe cargar los pesos del modelo")

    class _StubTokenizer:
        def __call__(
            self,
            queries: list[str],
            passages: list[str],
            *,
            truncation: bool,
            add_special_tokens: bool,
        ) -> dict[str, list[list[int]]]:
            assert truncation is False
            assert add_special_tokens is True
            # Simulamos 1 token por palabra en consulta + pasaje + 3 especiales.
            return {
                "input_ids": [
                    list(range(len(q.split()) + len(p.split()) + 3))
                    for q, p in zip(queries, passages, strict=True)
                ]
            }

    monkeypatch.setattr(reranker, "_load", _no_cargar_modelo)
    monkeypatch.setattr(reranker, "_load_tokenizer", lambda: _StubTokenizer())

    assert reranker.count_overlength("q", []) == 0
    passages = ["corto", "este pasaje tiene muchas palabras"]
    assert reranker.count_overlength("una consulta", passages) == 1
    assert reranker.count_overlength("una consulta", passages, max_length=20) == 0


@pytest.mark.models
def test_bge_reranker_real_orden_y_overlength() -> None:
    """Prueba real con ``BAAI/bge-reranker-v2-m3`` (requiere contenedor ``ml``)."""
    reranker = BgeReranker(device="cpu", use_fp16=False, max_length=512, batch_size=2)
    query = "¿Qué prácticas de IA están prohibidas?"
    pasaje_ai_act = (
        "RIA · CAPÍTULO II — PRÁCTICAS DE IA PROHIBIDAS · Art. 5 · Prácticas de IA prohibidas\n\n"
        "1. Quedan prohibidas las siguientes prácticas de IA:\n"
        "a) la introducción en el mercado, la puesta en servicio o la utilización de un sistema "
        "de IA que se sirva de técnicas subliminales que trasciendan la conciencia de una persona "
        "o de técnicas deliberadamente manipuladoras o engañosas."
    )
    pasaje_circular = (
        "CBE 5/2012 · CAPÍTULO I — Objeto y ámbito de aplicación · Norma 1 · Objeto\n\n"
        "La presente circular tiene por objeto dictar las normas precisas para el desarrollo y "
        "ejecución de las disposiciones de la Orden EHA/2899/2011, de 28 de octubre, de "
        "transparencia y protección del cliente de servicios bancarios."
    )

    scores = reranker.score(query, [pasaje_ai_act, pasaje_circular])
    assert len(scores) == 2
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores[0] > scores[1]

    pasaje_muy_largo = " ".join(["reglamento"] * 600)
    assert reranker.count_overlength(query, [pasaje_muy_largo], max_length=512) == 1
