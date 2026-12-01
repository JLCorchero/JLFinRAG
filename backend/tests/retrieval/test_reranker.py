"""Tests del reranker ``bge-reranker-v2-m3`` y su doble ``FakeReranker`` — T2.6."""

from __future__ import annotations

import numpy as np
import pytest

from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.reranker import (
    BgeReranker,
    OnnxInt8Reranker,
    TransformersReranker,
    _sigmoid,
    build_reranker,
)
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


def test_build_reranker_selecciona_backend() -> None:
    """La fábrica ``build_reranker`` instancia el backend configurado."""
    s_flag = RetrievalSettings(_env_file=None, reranker_backend="flag")
    assert isinstance(build_reranker(s_flag), BgeReranker)

    s_tr = RetrievalSettings(_env_file=None, reranker_backend="transformers")
    assert isinstance(build_reranker(s_tr), TransformersReranker)

    s_onnx = RetrievalSettings(
        _env_file=None,
        reranker_backend="onnx-int8",
        onnx_threads=2,
    )
    onnx_rr = build_reranker(s_onnx)
    assert isinstance(onnx_rr, OnnxInt8Reranker)
    assert onnx_rr.intra_op_num_threads == 2
    assert str(onnx_rr.cache_dir).endswith("bge-reranker-v2-m3-int8")

    with pytest.raises(ValueError, match="no soportado"):
        build_reranker(s_flag, backend="inexistente")


def test_transformers_reranker_lista_vacia_sin_cargar(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con lista vacía, ``TransformersReranker.score`` devuelve ``[]`` sin cargar modelo."""
    reranker = TransformersReranker()

    def _no_cargar() -> object:
        raise AssertionError("No debería cargar con lista vacía")

    monkeypatch.setattr(reranker, "_load", _no_cargar)
    monkeypatch.setattr(reranker, "_load_tokenizer", _no_cargar)
    assert reranker.score("consulta", []) == []


def test_transformers_reranker_reordena_por_longitud_lotes_y_restaura_orden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ordena por longitud, procesa por lotes y restaura el orden original tras sigmoide."""
    from contextlib import contextmanager

    reranker = TransformersReranker(max_length=64, batch_size=2)
    batches_recibidos: list[list[str]] = []

    class _FakeTensor:
        def __init__(self, data: list[float]) -> None:
            self._data = data

        def to(self, _device: str) -> _FakeTensor:
            return self

        def squeeze(self, _dim: int) -> _FakeTensor:
            return self

        def float(self) -> _FakeTensor:
            return self

        def cpu(self) -> _FakeTensor:
            return self

        def tolist(self) -> list[float] | float:
            return self._data[0] if len(self._data) == 1 else self._data

    class _FakeTokenizer:
        def __call__(
            self,
            queries: list[str],
            passages: list[str],
            *,
            truncation: bool,
            max_length: int,
            add_special_tokens: bool = True,
            padding: bool = False,
            return_tensors: str | None = None,
        ) -> dict[str, object]:
            assert truncation is True
            assert max_length == 64
            if return_tensors == "pt":
                assert padding is True
                batches_recibidos.append(list(passages))
                return {"input_ids": _FakeTensor([float(len(p.split())) for p in passages])}
            assert add_special_tokens is True
            return {
                "input_ids": [
                    list(range(len(q.split()) + len(p.split())))
                    for q, p in zip(queries, passages, strict=True)
                ]
            }

    logits_por_texto = {
        "uno": -2.0,
        "uno dos tres cuatro": 3.0,
        "uno dos": 0.0,
    }

    class _FakeModelOutput:
        def __init__(self, logits: _FakeTensor) -> None:
            self.logits = logits

    class _FakeModel:
        def __call__(self, *, input_ids: _FakeTensor) -> _FakeModelOutput:
            # Recuperamos los logits del último lote registrado según su tamaño.
            batch = batches_recibidos[-1]
            assert len(input_ids._data) == len(batch)
            return _FakeModelOutput(_FakeTensor([logits_por_texto[p] for p in batch]))

    class _FakeTorch:
        @contextmanager
        def inference_mode(self):
            yield

    monkeypatch.setattr(reranker, "_load_tokenizer", lambda: _FakeTokenizer())
    monkeypatch.setattr(reranker, "_load", lambda: (_FakeModel(), _FakeTorch(), "cpu"))

    passages = ["uno", "uno dos tres cuatro", "uno dos"]
    scores = reranker.score("q", passages)

    # Lote 1: los 2 más largos; Lote 2: el más corto.
    assert batches_recibidos == [
        ["uno dos tres cuatro", "uno dos"],
        ["uno"],
    ]
    esperado = [_sigmoid(-2.0), _sigmoid(3.0), _sigmoid(0.0)]
    assert scores == pytest.approx(esperado, rel=1e-9)


def test_sigmoid_estabilidad_y_rechazo_no_finito() -> None:
    """``_sigmoid`` evita overflow en extremos y rechaza NaN/Inf."""
    assert _sigmoid(0.0) == pytest.approx(0.5)
    assert _sigmoid(1000.0) == pytest.approx(1.0)
    assert _sigmoid(-1000.0) == pytest.approx(0.0)

    with pytest.raises(RuntimeError, match="no finito"):
        _sigmoid(float("nan"))
    with pytest.raises(RuntimeError, match="no finito"):
        _sigmoid(float("inf"))


@pytest.mark.models
def test_transformers_reranker_paridad_con_bge_reranker() -> None:
    """Paridad numérica ``TransformersReranker`` vs ``BgeReranker`` sobre 10 pares (≤ 1e-4)."""
    query = (
        "¿Qué obligaciones tienen las entidades financieras sobre incidentes graves "
        "relacionados con TIC?"
    )
    passages = [
        "DORA · Art. 19 · Notificación de incidentes graves relacionados con las TIC.",
        "DORA · Art. 17 · Proceso de gestión de incidentes relacionados con las TIC.",
        "DORA · Art. 12 · Políticas y procedimientos de copias de seguridad y recuperación.",
        "RIA · Art. 5 · Prácticas de inteligencia artificial prohibidas en la Unión.",
        "MiCA · Art. 70 · Custodia y administración de criptoactivos y fondos de clientes.",
        "RTS DORA 2024/1772 · Art. 8 · Umbrales de importancia para clasificar incidentes.",
        "RTS DORA 2024/1773 · Art. 5 · Evaluación de riesgos previa a la contratación TIC.",
        "RTS DORA 2024/1774 · Art. 6 · Cifrado y gestión de claves criptográficas.",
        "CBE 5/2012 · Norma 3 · Publicación de tipos de interés y comisiones aplicables.",
        "CBE 2/2016 · Norma 10 · Gobernanza y control interno de entidades de crédito.",
    ]

    ref = BgeReranker(device="cpu", use_fp16=False, max_length=640, batch_size=4)
    cand = TransformersReranker(device="cpu", use_fp16=False, max_length=640, batch_size=4)

    ref_scores = ref.score(query, passages)
    cand_scores = cand.score(query, passages)

    max_diff = max(abs(a - b) for a, b in zip(ref_scores, cand_scores, strict=True))
    assert max_diff <= 1e-4, f"Diferencia máxima excesiva: {max_diff}"


def test_onnx_int8_reranker_reordena_lotes_y_restaura_orden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``OnnxInt8Reranker`` ordena por longitud, ejecuta por lotes y restaura orden."""
    reranker = OnnxInt8Reranker(max_length=64, batch_size=2, intra_op_num_threads=2)
    batches_recibidos: list[list[str]] = []

    class _FakeTokenizer:
        def __call__(
            self,
            queries: list[str],
            passages: list[str],
            *,
            truncation: bool,
            max_length: int,
            add_special_tokens: bool = True,
            padding: bool = False,
            return_tensors: str | None = None,
        ) -> dict[str, object]:
            assert truncation is True
            assert max_length == 64
            if return_tensors == "np":
                assert padding is True
                batches_recibidos.append(list(passages))
                n = len(passages)
                return {
                    "input_ids": np.ones((n, 4), dtype=np.int64),
                    "attention_mask": np.ones((n, 4), dtype=np.int64),
                }
            assert add_special_tokens is True
            return {
                "input_ids": [
                    list(range(len(q.split()) + len(p.split())))
                    for q, p in zip(queries, passages, strict=True)
                ]
            }

    logits_por_texto = {
        "uno": -1.5,
        "uno dos tres cuatro": 2.5,
        "uno dos": 0.5,
    }

    class _FakeInput:
        def __init__(self, name: str) -> None:
            self.name = name

    class _FakeOrtSession:
        def get_inputs(self) -> list[_FakeInput]:
            return [_FakeInput("input_ids"), _FakeInput("attention_mask")]

        def run(self, _outputs: list[str], feed: dict[str, np.ndarray]) -> list[np.ndarray]:
            assert feed["input_ids"].dtype == np.int64
            batch = batches_recibidos[-1]
            return [np.array([[logits_por_texto[p]] for p in batch], dtype=np.float32)]

    monkeypatch.setattr(reranker, "_load_tokenizer", lambda: _FakeTokenizer())
    monkeypatch.setattr(reranker, "_load_session", lambda: _FakeOrtSession())

    passages = ["uno", "uno dos tres cuatro", "uno dos"]
    scores = reranker.score("q", passages)

    assert batches_recibidos == [["uno dos tres cuatro", "uno dos"], ["uno"]]
    esperado = [_sigmoid(-1.5), _sigmoid(2.5), _sigmoid(0.5)]
    assert scores == pytest.approx(esperado, rel=1e-6)


def _spearman_rank_corr(xs: list[float], ys: list[float]) -> float:
    """Correlación de Spearman sin depender de SciPy."""
    n = len(xs)
    rx = np.argsort(np.argsort(xs))
    ry = np.argsort(np.argsort(ys))
    d2 = float(np.sum((rx - ry) ** 2))
    return 1.0 - (6.0 * d2) / (n * (n * n - 1))


@pytest.mark.models
def test_onnx_int8_reranker_paridad_y_spearman() -> None:
    """``OnnxInt8Reranker`` frente a fp32: informa diff max/media y verifica Spearman >= 0.9."""
    query = (
        "¿Qué obligaciones tienen las entidades financieras sobre incidentes graves "
        "relacionados con TIC?"
    )
    passages = [
        "DORA · Art. 19 · Notificación de incidentes graves relacionados con las TIC.",
        "DORA · Art. 17 · Proceso de gestión de incidentes relacionados con las TIC.",
        "DORA · Art. 12 · Políticas y procedimientos de copias de seguridad y recuperación.",
        "RIA · Art. 5 · Prácticas de inteligencia artificial prohibidas en la Unión.",
        "MiCA · Art. 70 · Custodia y administración de criptoactivos y fondos de clientes.",
        "RTS DORA 2024/1772 · Art. 8 · Umbrales de importancia para clasificar incidentes.",
        "RTS DORA 2024/1773 · Art. 5 · Evaluación de riesgos previa a la contratación TIC.",
        "RTS DORA 2024/1774 · Art. 6 · Cifrado y gestión de claves criptográficas.",
        "CBE 5/2012 · Norma 3 · Publicación de tipos de interés y comisiones aplicables.",
        "CBE 2/2016 · Norma 10 · Gobernanza y control interno de entidades de crédito.",
    ]

    fp32 = TransformersReranker(device="cpu", use_fp16=False, max_length=640, batch_size=4)
    fp32_scores = fp32.score(query, passages)
    del fp32
    import gc

    gc.collect()

    int8 = OnnxInt8Reranker(max_length=640, batch_size=4, intra_op_num_threads=2)
    int8_scores = int8.score(query, passages)

    diffs = [abs(a - b) for a, b in zip(fp32_scores, int8_scores, strict=True)]
    max_diff = max(diffs)
    mean_diff = sum(diffs) / len(diffs)
    spearman = _spearman_rank_corr(fp32_scores, int8_scores)
    top5_fp32 = sorted(range(len(passages)), key=lambda i: -fp32_scores[i])[:5]
    top5_int8 = sorted(range(len(passages)), key=lambda i: -int8_scores[i])[:5]
    print(
        f"\n[ONNX INT8 vs FP32] max_diff={max_diff:.6f} mean_diff={mean_diff:.6f} "
        f"spearman={spearman:.4f} top5_fp32={top5_fp32} top5_int8={top5_int8}"
    )
    assert spearman >= 0.9, f"Spearman demasiado bajo: {spearman}"
