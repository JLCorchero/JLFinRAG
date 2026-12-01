"""Reranker ``bge-reranker-v2-m3``, backends alternativos y conteo de pares (T2.6 / T3.0).

En el Mac (D10) ``torch``, ``transformers``, ``FlagEmbedding`` y ``onnxruntime`` no
están instalados: se importan de forma perezosa dentro de los métodos correspondientes
para que ``finrag.retrieval`` se importe y se teste sin ellos.
"""

from __future__ import annotations

import math
import numbers
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from finrag.retrieval.embedder import resolve_device

if TYPE_CHECKING:
    from finrag.retrieval.config import RetrievalSettings


class Reranker(Protocol):
    """Interfaz de un reranker cross-encoder (``BgeReranker``, ``TransformersReranker``, etc.)."""

    model_name: str

    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


def _sanitize_slug(model_name: str) -> str:
    """Genera un slug seguro para directorios a partir de un identificador de modelo HF."""
    raw = model_name.rstrip("/").split("/")[-1].lower()
    slug = re.sub(r"[^a-z0-9.-]+", "-", raw).strip("-")
    if not slug:
        raise ValueError(f"Nombre de modelo inválido para slug: {model_name!r}")
    return slug


def _sigmoid(logit: float) -> float:
    """Sigmoide numéricamente estable en coma flotante de doble precisión."""
    if not math.isfinite(logit):
        raise RuntimeError(f"Logit de reranker no finito: {logit}")
    if logit >= 0.0:
        return 1.0 / (1.0 + math.exp(-logit))
    exp_x = math.exp(logit)
    return exp_x / (1.0 + exp_x)


def _validate_scores(scores: list[float], expected_len: int) -> list[float]:
    """Valida longitud, finitud y rango ``[0, 1]`` de las puntuaciones del reranker."""
    if len(scores) != expected_len:
        raise RuntimeError(
            f"El reranker devolvió {len(scores)} puntuaciones para {expected_len} pasajes"
        )
    for value in scores:
        if not math.isfinite(value) or not (0.0 <= value <= 1.0):
            raise RuntimeError(f"Puntuación de reranker inválida (fuera de [0, 1]): {value}")
    return scores


def _count_overlength_with_tokenizer(
    tokenizer: Any,
    query: str,
    passages: Sequence[str],
    max_length: int,
) -> int:
    """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
    if not passages:
        return 0
    encoded = tokenizer(
        [query] * len(passages),
        list(passages),
        truncation=False,
        add_special_tokens=True,
    )
    return sum(1 for ids in encoded["input_ids"] if len(ids) > max_length)


def _order_passages_by_length(
    tokenizer: Any,
    query: str,
    passages: Sequence[str],
    max_length: int,
) -> list[int]:
    """Devuelve los índices de ``passages`` ordenados de mayor a menor longitud de tokens."""
    encoded_lengths = tokenizer(
        [query] * len(passages),
        list(passages),
        truncation=True,
        max_length=max_length,
        add_special_tokens=True,
    )["input_ids"]
    return sorted(
        range(len(passages)),
        key=lambda idx: len(encoded_lengths[idx]),
        reverse=True,
    )


class BgeReranker(Reranker):
    """Reranker ``BAAI/bge-reranker-v2-m3`` sobre ``FlagEmbedding.FlagReranker``.

    Carga el modelo de forma perezosa en el primer ``score`` con pasajes no vacíos.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "auto",
        use_fp16: bool = False,
        max_length: int = 640,
        batch_size: int = 8,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.use_fp16 = use_fp16
        self.max_length = max_length
        self.batch_size = batch_size
        self._model = None
        self._tokenizer = None

    def _load(self):
        """Carga ``FlagReranker`` (importación perezosa de FlagEmbedding, D10)."""
        if self._model is None:
            from FlagEmbedding import FlagReranker  # importación perezosa (D10)

            self._model = FlagReranker(
                self.model_name,
                use_fp16=self.use_fp16,
                devices=[resolve_device(self.device)],
                batch_size=self.batch_size,
                max_length=self.max_length,
            )
        return self._model

    def _load_tokenizer(self):
        """Carga únicamente ``AutoTokenizer`` sin descargar ni cargar pesos (D10)."""
        if self._tokenizer is None:
            from transformers import AutoTokenizer  # importación perezosa (D10)

            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        return self._tokenizer

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Puntúa cada pasaje respecto a ``query`` en ``[0, 1]`` (sigmoide)."""
        if not passages:
            return []

        pairs = [[query, passage] for passage in passages]
        raw = self._load().compute_score(pairs, normalize=True)

        es_escalar = isinstance(raw, numbers.Real) or getattr(raw, "ndim", None) == 0
        scores = [float(raw)] if es_escalar else [float(v) for v in raw]
        return _validate_scores(scores, len(passages))

    def count_overlength(
        self,
        query: str,
        passages: Sequence[str],
        *,
        max_length: int | None = None,
    ) -> int:
        """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
        limit = self.max_length if max_length is None else max_length
        if not passages:
            return 0
        return _count_overlength_with_tokenizer(self._load_tokenizer(), query, passages, limit)


class TransformersReranker(Reranker):
    """Reranker directo sobre ``transformers.AutoModelForSequenceClassification``.

    Evita el bucle de sondeo OOM (doble *forward pass*) de ``FlagEmbedding`` 1.4.2.
    Ordena los pares por longitud tokenizada para minimizar el padding por lote,
    ejecuta bajo ``torch.inference_mode()`` y aplica sigmoide en fp32.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "auto",
        use_fp16: bool = False,
        max_length: int = 640,
        batch_size: int = 8,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size debe ser >= 1")
        if max_length < 1:
            raise ValueError("max_length debe ser >= 1")
        self.model_name = model_name
        self.device = device
        self.use_fp16 = use_fp16
        self.max_length = max_length
        self.batch_size = batch_size
        self._model: Any = None
        self._tokenizer: Any = None
        self._torch: Any = None
        self._resolved_device: str | None = None

    def _load_tokenizer(self) -> Any:
        """Carga únicamente ``AutoTokenizer`` de forma perezosa (D10)."""
        if self._tokenizer is None:
            from transformers import AutoTokenizer  # importación perezosa (D10)

            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        return self._tokenizer

    def _load(self) -> tuple[Any, Any, str]:
        """Carga ``AutoModelForSequenceClassification`` y ``torch`` en modo eval (D10)."""
        if self._model is None or self._torch is None or self._resolved_device is None:
            import torch  # importación perezosa (D10)
            from transformers import AutoModelForSequenceClassification  # importación perezosa

            resolved = resolve_device(self.device)
            model = AutoModelForSequenceClassification.from_pretrained(self.model_name)
            if self.use_fp16 and resolved != "cpu":
                model = model.half()
            model = model.to(resolved)
            model.eval()
            self._model = model
            self._torch = torch
            self._resolved_device = resolved
        return self._model, self._torch, self._resolved_device

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Puntúa cada pasaje respecto a ``query`` en ``[0, 1]`` manteniendo el orden original."""
        if not passages:
            return []

        tokenizer = self._load_tokenizer()
        model, torch_mod, device = self._load()
        ordered_indices = _order_passages_by_length(tokenizer, query, passages, self.max_length)

        scores = [0.0] * len(passages)
        with torch_mod.inference_mode():
            for start in range(0, len(ordered_indices), self.batch_size):
                batch_indices = ordered_indices[start : start + self.batch_size]
                batch_passages = [passages[idx] for idx in batch_indices]
                inputs = tokenizer(
                    [query] * len(batch_passages),
                    batch_passages,
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                )
                inputs = {k: v.to(device) for k, v in inputs.items()}
                logits = model(**inputs).logits
                logits_fp32 = logits.squeeze(-1).float().cpu().tolist()
                logits_list = (
                    [float(logits_fp32)]
                    if isinstance(logits_fp32, numbers.Real)
                    else [float(v) for v in logits_fp32]
                )
                if len(logits_list) != len(batch_indices):
                    raise RuntimeError(
                        f"El modelo devolvió {len(logits_list)} logits para "
                        f"{len(batch_indices)} pasajes"
                    )
                for idx, logit in zip(batch_indices, logits_list, strict=True):
                    scores[idx] = _sigmoid(logit)

        return _validate_scores(scores, len(passages))

    def count_overlength(
        self,
        query: str,
        passages: Sequence[str],
        *,
        max_length: int | None = None,
    ) -> int:
        """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
        limit = self.max_length if max_length is None else max_length
        if not passages:
            return 0
        return _count_overlength_with_tokenizer(self._load_tokenizer(), query, passages, limit)


class OnnxInt8Reranker(Reranker):
    """Reranker ONNX Runtime con cuantización dinámica INT8 (``QuantType.QInt8``).

    Exporta el modelo con ``torch.onnx.export`` y lo cuantiza dinámicamente con
    ``onnxruntime.quantization.quantize_dynamic`` (``per_channel=False``,
    ``reduce_range=True`` como configuración portable para x86_64 con y sin VNNI),
    cacheando ``model_quantized.onnx`` en disco.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        *,
        cache_dir: Path | None = None,
        max_length: int = 640,
        batch_size: int = 8,
        intra_op_num_threads: int | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size debe ser >= 1")
        if max_length < 1:
            raise ValueError("max_length debe ser >= 1")
        if intra_op_num_threads is not None and intra_op_num_threads < 1:
            raise ValueError("intra_op_num_threads debe ser >= 1")
        self.model_name = model_name
        base_cache = Path("data/models/onnx") / f"{_sanitize_slug(model_name)}-int8"
        self.cache_dir = base_cache if cache_dir is None else cache_dir
        self.max_length = max_length
        self.batch_size = batch_size
        self.intra_op_num_threads = intra_op_num_threads
        self._tokenizer: Any = None
        self._session: Any = None

    @property
    def quantized_model_path(self) -> Path:
        """Ruta al artefacto ONNX INT8 cacheado."""
        return self.cache_dir / "model_quantized.onnx"

    def _load_tokenizer(self) -> Any:
        """Carga únicamente ``AutoTokenizer`` de forma perezosa (D10)."""
        if self._tokenizer is None:
            from transformers import AutoTokenizer  # importación perezosa (D10)

            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        return self._tokenizer

    def _export_and_quantize(self) -> None:
        """Exporta el modelo a ONNX fp32 y cuantiza a INT8 en subprocesos aislados.

        Separar exportación (PyTorch) y cuantización (ONNX Runtime) en subprocesos
        distintos evita que coexistan en RAM (~6-7 GB) y previene OOM en runners de
        7-8 GB.
        """
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        export_dir = self.cache_dir / "_tmp_export"
        export_dir.mkdir(parents=True, exist_ok=True)
        fp32_path = export_dir / "model_fp32.onnx"
        tmp_quant_path = self.cache_dir / "model_quantized.onnx.tmp"

        export_script = (
            "import sys, torch; "
            "from transformers import AutoModelForSequenceClassification, AutoTokenizer; "
            "model_name, out_path = sys.argv[1], sys.argv[2]; "
            "tok = AutoTokenizer.from_pretrained(model_name); "
            "model = AutoModelForSequenceClassification.from_pretrained(model_name); "
            "model.eval(); "
            "dummy = tok('consulta', 'pasaje', return_tensors='pt'); "
            "ids = dummy['input_ids'].to(dtype=torch.int64); "
            "mask = dummy['attention_mask'].to(dtype=torch.int64); "
            "torch.onnx.export("
            "model, (ids, mask), out_path, "
            "input_names=['input_ids', 'attention_mask'], "
            "output_names=['logits'], "
            "dynamic_axes={"
            "'input_ids': {0: 'batch_size', 1: 'sequence_length'}, "
            "'attention_mask': {0: 'batch_size', 1: 'sequence_length'}, "
            "'logits': {0: 'batch_size'}"
            "}, "
            "opset_version=17, do_constant_folding=True, dynamo=False)"
        )
        quant_script = (
            "import sys; "
            "from onnxruntime.quantization import QuantType, quantize_dynamic; "
            "quantize_dynamic("
            "model_input=sys.argv[1], model_output=sys.argv[2], "
            "op_types_to_quantize=['MatMul', 'Gemm'], "
            "per_channel=False, reduce_range=True, weight_type=QuantType.QInt8, "
            "extra_options={'DisableShapeInference': True})"
        )

        try:
            subprocess.run(
                [sys.executable, "-c", export_script, self.model_name, str(fp32_path)],
                check=True,
            )
            subprocess.run(
                [sys.executable, "-c", quant_script, str(fp32_path), str(tmp_quant_path)],
                check=True,
            )
            os.replace(tmp_quant_path, self.quantized_model_path)
        finally:
            shutil.rmtree(export_dir, ignore_errors=True)
            if tmp_quant_path.exists():
                tmp_quant_path.unlink()

    def _load_session(self) -> Any:
        """Carga la sesión de ONNX Runtime (exportando/cuantizando si no está en caché)."""
        if self._session is None:
            import onnxruntime as ort  # importación perezosa (D10)

            if not self.quantized_model_path.exists():
                self._export_and_quantize()

            sess_options = ort.SessionOptions()
            if self.intra_op_num_threads is not None:
                sess_options.intra_op_num_threads = self.intra_op_num_threads
            self._session = ort.InferenceSession(
                str(self.quantized_model_path),
                sess_options=sess_options,
                providers=["CPUExecutionProvider"],
            )
        return self._session

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Puntúa cada pasaje respecto a ``query`` en ``[0, 1]`` manteniendo el orden original."""
        if not passages:
            return []

        tokenizer = self._load_tokenizer()
        session = self._load_session()
        expected_inputs = {inp.name for inp in session.get_inputs()}
        ordered_indices = _order_passages_by_length(tokenizer, query, passages, self.max_length)

        scores = [0.0] * len(passages)
        for start in range(0, len(ordered_indices), self.batch_size):
            batch_indices = ordered_indices[start : start + self.batch_size]
            batch_passages = [passages[idx] for idx in batch_indices]
            encoded = tokenizer(
                [query] * len(batch_passages),
                batch_passages,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="np",
            )
            feed = {
                name: np.asarray(encoded[name], dtype=np.int64)
                for name in expected_inputs
                if name in encoded
            }
            logits = np.asarray(session.run(["logits"], feed)[0], dtype=np.float32)
            logits_flat = logits.reshape(-1).tolist()
            if len(logits_flat) != len(batch_indices):
                raise RuntimeError(
                    f"El modelo ONNX devolvió {len(logits_flat)} logits para "
                    f"{len(batch_indices)} pasajes"
                )
            for idx, logit in zip(batch_indices, logits_flat, strict=True):
                scores[idx] = _sigmoid(float(logit))

        return _validate_scores(scores, len(passages))

    def count_overlength(
        self,
        query: str,
        passages: Sequence[str],
        *,
        max_length: int | None = None,
    ) -> int:
        """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
        limit = self.max_length if max_length is None else max_length
        if not passages:
            return 0
        return _count_overlength_with_tokenizer(self._load_tokenizer(), query, passages, limit)


def build_reranker(
    settings: RetrievalSettings,
    *,
    backend: str | None = None,
    device: str | None = None,
    max_length: int | None = None,
    threads: int | None = None,
) -> Reranker:
    """Construye el reranker según ``settings.reranker_backend`` (o ``backend`` explícito)."""
    selected = settings.reranker_backend if backend is None else backend
    effective_device = settings.embed_device if device is None else device
    effective_max_length = settings.rerank_max_length if max_length is None else max_length

    if selected == "flag":
        return BgeReranker(
            model_name=settings.reranker_model,
            device=effective_device,
            use_fp16=settings.use_fp16,
            max_length=effective_max_length,
            batch_size=settings.rerank_batch_size,
        )
    if selected == "transformers":
        return TransformersReranker(
            model_name=settings.reranker_model,
            device=effective_device,
            use_fp16=settings.use_fp16,
            max_length=effective_max_length,
            batch_size=settings.rerank_batch_size,
        )
    if selected == "onnx-int8":
        cache_dir = settings.onnx_cache_dir / f"{_sanitize_slug(settings.reranker_model)}-int8"
        effective_threads = settings.onnx_threads if threads is None else threads
        return OnnxInt8Reranker(
            model_name=settings.reranker_model,
            cache_dir=cache_dir,
            max_length=effective_max_length,
            batch_size=settings.rerank_batch_size,
            intra_op_num_threads=effective_threads,
        )
    raise ValueError(f"Backend de reranker no soportado: {selected!r}")
