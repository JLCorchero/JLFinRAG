"""Tests del reranker ``bge-reranker-v2-m3`` y su doble ``FakeReranker`` — T2.6."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.reranker import (
    BgeReranker,
    OnnxInt8Reranker,
    TransformersReranker,
    _resolve_effective_max_length,
    _sigmoid,
    _validate_single_logit_config,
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
    assert str(onnx_rr.cache_dir).endswith("mmarco-mminilmv2-l12-h384-v1-int8")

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

    ref_logits = ref.score_logits(query, passages)
    cand_logits = cand.score_logits(query, passages)
    max_logit_diff = max(abs(a - b) for a, b in zip(ref_logits, cand_logits, strict=True))
    assert max_logit_diff <= 1e-3, f"Diferencia máxima en logits excesiva: {max_logit_diff}"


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
    """``OnnxInt8Reranker`` frente a fp32: diff max/media y Spearman con per_channel False/True."""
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

    import gc

    scores_by_pc: dict[bool, list[float]] = {}
    for per_channel in (False, True):
        int8 = OnnxInt8Reranker(
            max_length=640,
            batch_size=4,
            intra_op_num_threads=2,
            per_channel=per_channel,
        )
        scores_by_pc[per_channel] = int8.score(query, passages)
        del int8
        gc.collect()

    fp32 = TransformersReranker(device="cpu", use_fp16=False, max_length=640, batch_size=4)
    fp32_scores = fp32.score(query, passages)
    del fp32
    gc.collect()

    top5_fp32 = sorted(range(len(passages)), key=lambda i: -fp32_scores[i])[:5]
    for per_channel, int8_scores in scores_by_pc.items():
        diffs = [abs(a - b) for a, b in zip(fp32_scores, int8_scores, strict=True)]
        max_diff = max(diffs)
        mean_diff = sum(diffs) / len(diffs)
        spearman = _spearman_rank_corr(fp32_scores, int8_scores)
        top5_int8 = sorted(range(len(passages)), key=lambda i: -int8_scores[i])[:5]
        print(
            f"\n[ONNX INT8 per_channel={per_channel} vs FP32] "
            f"max_diff={max_diff:.6f} mean_diff={mean_diff:.6f} "
            f"spearman={spearman:.4f} top5_fp32={top5_fp32} top5_int8={top5_int8}"
        )
        assert spearman >= 0.9, f"Spearman demasiado bajo (per_channel={per_channel}): {spearman}"


def test_build_reranker_modelo_y_per_channel() -> None:
    """``build_reranker`` propaga ``reranker_model``, ``rerank_batch_size`` y ``per_channel``."""
    settings = RetrievalSettings(
        _env_file=None,
        reranker_backend="onnx-int8",
        reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        rerank_batch_size=4,
        onnx_threads=2,
        onnx_per_channel=True,
    )
    rr = build_reranker(settings)
    assert isinstance(rr, OnnxInt8Reranker)
    assert rr.model_name == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    assert rr.batch_size == 4
    assert rr.per_channel is True
    assert str(rr.cache_dir).endswith("mmarco-mminilmv2-l12-h384-v1-int8-pc")


def test_resolve_effective_max_length_recorta_y_avisa(caplog: pytest.LogCaptureFixture) -> None:
    """Recorta a ``min(requested, tokenizer.model_max_length, max_position_embeddings - 2)``."""
    tok = SimpleNamespace(model_max_length=512)
    cfg = SimpleNamespace(model_type="xlm-roberta", max_position_embeddings=514)
    with caplog.at_level(logging.WARNING):
        eff = _resolve_effective_max_length(640, tok, cfg, model_name="mini")
    assert eff == 512
    assert "recortado de 640 a 512" in caplog.text

    # Si tokenizer tiene valor sin límite (1e30), aplica max_position_embeddings - 2.
    tok_unbounded = SimpleNamespace(model_max_length=10**30)
    assert _resolve_effective_max_length(640, tok_unbounded, cfg) == 512

    # Si no se recorta, no emite warning.
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        assert _resolve_effective_max_length(256, tok, cfg) == 256
    assert caplog.records == []


def test_validate_single_logit_config_rechaza_multiclase() -> None:
    """Rechaza modelos con ``num_labels != 1``."""
    _validate_single_logit_config(SimpleNamespace(num_labels=1), "ok")
    with pytest.raises(ValueError, match="num_labels=2"):
        _validate_single_logit_config(SimpleNamespace(num_labels=2), "bad/model")


def test_onnx_metadata_validacion_y_session_options(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida ``metadata.json`` (coincide/falta/desactualizado/sha256) y ``SessionOptions``."""
    import finrag.retrieval.reranker as reranker_mod

    cache_dir = tmp_path / "onnx-cache"
    cache_dir.mkdir(parents=True)
    model_path = cache_dir / "model_quantized.onnx"
    meta_path = cache_dir / "metadata.json"

    fake_bytes = b"fake-onnx-model-bytes"
    model_path.write_bytes(fake_bytes)
    good_sha = hashlib.sha256(fake_bytes).hexdigest()

    rr = OnnxInt8Reranker(
        model_name="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        cache_dir=cache_dir,
        intra_op_num_threads=2,
        per_channel=False,
    )

    def _write_meta(
        *,
        model_name: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        revision: str = "rev-1",
        per_channel: bool = False,
        sha: str = good_sha,
    ) -> None:
        meta_path.write_text(
            json.dumps(
                {
                    "model_name": model_name,
                    "model_revision": revision,
                    "opset": 17,
                    "quant_config": {
                        "per_channel": per_channel,
                        "reduce_range": True,
                        "weight_type": "QInt8",
                        "op_types": ["MatMul", "Gemm"],
                    },
                    "versions": {"onnxruntime": "1.0", "onnx": "1.0", "torch": "2.0"},
                    "sha256": sha,
                }
            ),
            encoding="utf-8",
        )

    export_calls = 0

    def _fake_export() -> None:
        nonlocal export_calls
        export_calls += 1
        model_path.write_bytes(fake_bytes)
        _write_meta()

    monkeypatch.setattr(rr, "_export_and_quantize", _fake_export)
    monkeypatch.setattr(reranker_mod, "_resolve_hf_revision", lambda _name: "rev-1")

    # 1. Metadata coincide -> no reexporta.
    _write_meta()
    rr._validate_or_refresh_artifact()
    assert export_calls == 0

    # 2. Cambia per_channel o model_name -> reexporta.
    _write_meta(per_channel=True)
    rr._validate_or_refresh_artifact()
    assert export_calls == 1

    _write_meta(model_name="otro/modelo")
    rr._validate_or_refresh_artifact()
    assert export_calls == 2

    # Con revision=None, un cambio remoto de revisión NO dispara reexportación.
    _write_meta(revision="rev-old")
    rr._validate_or_refresh_artifact()
    assert export_calls == 2

    # 3. Falta metadata.json -> reexporta.
    meta_path.unlink()
    rr._validate_or_refresh_artifact()
    assert export_calls == 3

    # 4. sha256 incorrecto -> error claro sin reexportar.
    _write_meta(sha="0" * 64)
    with pytest.raises(RuntimeError, match="sha256"):
        rr._validate_or_refresh_artifact()
    assert export_calls == 3

    # 5. SessionOptions configurado correctamente al cargar sesión.
    _write_meta()
    captured: dict[str, object] = {}

    class _FakeSessionOptions:
        def __init__(self) -> None:
            self.intra_op_num_threads = 0
            self.inter_op_num_threads = 0
            self.execution_mode = None
            self.graph_optimization_level = None

    def _fake_inference_session(
        path: str,
        *,
        sess_options: _FakeSessionOptions,
        providers: list[str],
    ) -> str:
        captured["path"] = path
        captured["opts"] = sess_options
        captured["providers"] = providers
        return "fake-session"

    class _FakeOrt:
        SessionOptions = _FakeSessionOptions
        ExecutionMode = SimpleNamespace(ORT_SEQUENTIAL="SEQ")
        GraphOptimizationLevel = SimpleNamespace(ORT_ENABLE_ALL="ALL")
        InferenceSession = staticmethod(_fake_inference_session)

    monkeypatch.setitem(sys.modules, "onnxruntime", _FakeOrt)
    assert rr._load_session() == "fake-session"
    opts = captured["opts"]
    assert isinstance(opts, _FakeSessionOptions)
    assert opts.intra_op_num_threads == 2
    assert opts.inter_op_num_threads == 1
    assert opts.execution_mode == "SEQ"
    assert opts.graph_optimization_level == "ALL"
    assert captured["providers"] == ["CPUExecutionProvider"]


def test_hf_offline_sin_llamadas_de_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con ``HF_HUB_OFFLINE=1`` no se llama a ``HfApi`` y se pasa ``local_files_only=True``."""
    import finrag.retrieval.reranker as reranker_mod

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    class _FailHfApi:
        def __init__(self) -> None:
            raise AssertionError("No debería instanciarse HfApi en modo offline")

    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(HfApi=_FailHfApi))
    assert reranker_mod._resolve_hf_revision("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1") is None

    calls: list[tuple[str, str, dict[str, object]]] = []

    class _FakeTok:
        @staticmethod
        def from_pretrained(name: str, **kwargs: object) -> str:
            calls.append(("tok", name, kwargs))
            return "tok"

    class _FakeModel:
        config = SimpleNamespace(num_labels=1)

        def to(self, _dev: str) -> _FakeModel:
            return self

        def eval(self) -> None:
            return None

    class _FakeAutoModel:
        @staticmethod
        def from_pretrained(name: str, **kwargs: object) -> _FakeModel:
            calls.append(("model", name, kwargs))
            return _FakeModel()

    class _FakeTorch:
        pass

    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(AutoTokenizer=_FakeTok, AutoModelForSequenceClassification=_FakeAutoModel),
    )
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch)

    rr = TransformersReranker(model_name="org/modelo", device="cpu", revision="sha-123")
    rr.load()
    assert calls == [
        ("tok", "org/modelo", {"revision": "sha-123", "local_files_only": True}),
        ("model", "org/modelo", {"revision": "sha-123", "local_files_only": True}),
    ]


def test_onnx_revision_fijada_y_sin_revision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Revisión fijada valida sin red; sin revisión fijada nunca reexporta ante cambio remoto."""
    import finrag.retrieval.reranker as reranker_mod

    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    cache_dir = tmp_path / "onnx-rev"
    cache_dir.mkdir(parents=True)
    model_path = cache_dir / "model_quantized.onnx"
    meta_path = cache_dir / "metadata.json"
    fake_bytes = b"onnx-rev-bytes"
    model_path.write_bytes(fake_bytes)
    good_sha = hashlib.sha256(fake_bytes).hexdigest()

    def _write_meta(revision: str | None) -> None:
        meta_path.write_text(
            json.dumps(
                {
                    "model_name": "org/reranker",
                    "model_revision": revision,
                    "opset": 17,
                    "quant_config": {
                        "per_channel": False,
                        "reduce_range": True,
                        "weight_type": "QInt8",
                        "op_types": ["MatMul", "Gemm"],
                    },
                    "versions": {"onnxruntime": "1.0", "onnx": "1.0", "torch": "2.0"},
                    "sha256": good_sha,
                }
            ),
            encoding="utf-8",
        )

    def _fail_resolve(_name: str) -> str:
        raise AssertionError("Con revisión fijada no debe consultar la red")

    monkeypatch.setattr(reranker_mod, "_resolve_hf_revision", _fail_resolve)

    rr_pinned = OnnxInt8Reranker(
        model_name="org/reranker", cache_dir=cache_dir, revision="sha-pinned"
    )
    export_calls = 0

    def _fake_export() -> None:
        nonlocal export_calls
        export_calls += 1
        _write_meta("sha-pinned")

    monkeypatch.setattr(rr_pinned, "_export_and_quantize", _fake_export)

    # Revisión fijada coincide -> no reexporta ni consulta red.
    _write_meta("sha-pinned")
    rr_pinned._validate_or_refresh_artifact()
    assert export_calls == 0

    # Revisión fijada no coincide -> reexporta sin consultar red.
    _write_meta("sha-other")
    rr_pinned._validate_or_refresh_artifact()
    assert export_calls == 1

    # Sin revisión fijada: cambio remoto solo registra aviso y NO reexporta.
    rr_unpinned = OnnxInt8Reranker(model_name="org/reranker", cache_dir=cache_dir, revision=None)
    monkeypatch.setattr(rr_unpinned, "_export_and_quantize", _fake_export)
    monkeypatch.setattr(reranker_mod, "_resolve_hf_revision", lambda _name: "sha-remote-new")
    _write_meta("sha-local-old")
    with caplog.at_level(logging.WARNING):
        rr_unpinned._validate_or_refresh_artifact()
    assert export_calls == 1
    assert "difiere de la cacheada" in caplog.text


def test_settings_reranker_revision_y_build_reranker(monkeypatch: pytest.MonkeyPatch) -> None:
    """``RetrievalSettings`` normaliza ``RERANKER_REVISION`` y ``build_reranker`` lo propaga."""
    monkeypatch.setenv("RERANKER_REVISION", "  ")
    settings_empty = RetrievalSettings(_env_file=None)
    assert settings_empty.reranker_revision is None

    monkeypatch.setenv("RERANKER_REVISION", "abc123def")
    settings_pinned = RetrievalSettings(_env_file=None)
    assert settings_pinned.reranker_revision == "abc123def"

    rr = build_reranker(settings_pinned, backend="transformers")
    assert isinstance(rr, TransformersReranker)
    assert rr.revision == "abc123def"


def test_score_logits_coherente_con_score_sin_modelos(monkeypatch: pytest.MonkeyPatch) -> None:
    """``score_logits`` y ``score`` son coherentes en los tres backends sin cargar pesos."""
    # 1. BgeReranker usa normalize=False en score_logits.
    bge = BgeReranker()
    seen_normalize: list[bool] = []

    class _StubFlag:
        def compute_score(self, pairs: list[list[str]], *, normalize: bool = False) -> list[float]:
            seen_normalize.append(normalize)
            return [-1.5, 2.0] if not normalize else [_sigmoid(-1.5), _sigmoid(2.0)]

    monkeypatch.setattr(bge, "_load", lambda: _StubFlag())
    assert bge.score_logits("q", ["p1", "p2"]) == pytest.approx([-1.5, 2.0])
    assert seen_normalize == [False]
    assert bge.score("q", []) == []
    assert bge.score_logits("q", []) == []

    # 2. TransformersReranker: score == sigmoid(score_logits).
    tr = TransformersReranker(device="cpu", batch_size=2)

    class _FakeTensor:
        def __init__(self, values: list[float]) -> None:
            self._values = values
            self.shape = (len(values), 1)

        def to(self, _dev: str) -> _FakeTensor:
            return self

        def squeeze(self, _dim: int) -> _FakeTensor:
            return self

        def float(self) -> _FakeTensor:
            return self

        def cpu(self) -> _FakeTensor:
            return self

        def tolist(self) -> list[float]:
            return list(self._values)

    class _FakeModel:
        def __call__(self, **inputs):
            batch_n = len(inputs["input_ids"])
            return SimpleNamespace(logits=_FakeTensor([float(i) - 0.5 for i in range(batch_n)]))

    class _NoGrad:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_args) -> None:
            return None

    class _FakeTokDict:
        model_max_length = 512

        def __call__(self, _q, p, padding=False, **_kw):
            seqs = [[1] * (len(x) + 1) for x in p]
            if padding and seqs:
                max_len = max(len(s) for s in seqs)
                seqs = [s + [0] * (max_len - len(s)) for s in seqs]
            return {"input_ids": seqs, "attention_mask": seqs}

    class _FakeListWrapper:
        def __init__(self, data) -> None:
            self._data = data

        def to(self, _dev: str) -> _FakeListWrapper:
            return self

        def __len__(self) -> int:
            return len(self._data)

    class _FakeTokPt(_FakeTokDict):
        def __call__(self, _q, p, return_tensors=None, padding=False, **_kw):
            out = super().__call__(_q, p, padding=padding)
            if return_tensors == "pt":
                return {k: _FakeListWrapper(v) for k, v in out.items()}
            return out

    tr._tokenizer = _FakeTokPt()
    tr._model = _FakeModel()
    tr._torch = SimpleNamespace(inference_mode=lambda: _NoGrad())
    tr._resolved_device = "cpu"
    tr._config = SimpleNamespace(model_type="xlm-roberta", max_position_embeddings=514)

    logits_tr = tr.score_logits("q", ["corto", "pasaje mucho más largo"])
    scores_tr = tr.score("q", ["corto", "pasaje mucho más largo"])
    assert scores_tr == pytest.approx([_sigmoid(v) for v in logits_tr])

    # 3. OnnxInt8Reranker: score == sigmoid(score_logits).
    ox = OnnxInt8Reranker(batch_size=2)
    ox._tokenizer = _FakeTokDict()
    ox._config = SimpleNamespace(model_type="xlm-roberta", max_position_embeddings=514)

    class _FakeSession:
        def get_inputs(self):
            return [SimpleNamespace(name="input_ids"), SimpleNamespace(name="attention_mask")]

        def run(self, _out, feed):
            n = len(feed["input_ids"])
            return [np.array([[float(i) * 1.25 - 0.5] for i in range(n)], dtype=np.float32)]

    ox._session = _FakeSession()
    logits_ox = ox.score_logits("q", ["uno", "dos tres cuatro"])
    scores_ox = ox.score("q", ["uno", "dos tres cuatro"])
    assert scores_ox == pytest.approx([_sigmoid(v) for v in logits_ox])


def test_onnx_export_and_quantize_scripts_compilan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Los scripts Python generados por ``_export_and_quantize`` deben compilar sin SyntaxError."""
    from types import SimpleNamespace

    from finrag.retrieval import reranker as reranker_mod

    for rev in (None, "rev-test-123"):
        captured_scripts: list[str] = []

        def _fake_run(
            cmd: list[str], *, _out: list[str] = captured_scripts, **_kwargs: object
        ) -> SimpleNamespace:
            if len(cmd) >= 3 and cmd[1] == "-c":
                _out.append(cmd[2])
            return SimpleNamespace(returncode=0)

        monkeypatch.setattr(reranker_mod.subprocess, "run", _fake_run)
        monkeypatch.setattr(reranker_mod.os, "replace", lambda _src, _dst: None)
        ox = OnnxInt8Reranker(
            model_name="BAAI/bge-reranker-v2-m3",
            revision=rev,
            cache_dir=tmp_path / f"cache_{rev or 'none'}",
        )
        ox._config = SimpleNamespace(
            model_type="xlm-roberta", max_position_embeddings=514, num_labels=1
        )
        monkeypatch.setattr(ox, "_write_metadata", lambda _rev: None)
        ox._export_and_quantize()

        assert len(captured_scripts) == 2
        for idx, script in enumerate(captured_scripts):
            compile(script, f"<export_{idx}>", "exec")
