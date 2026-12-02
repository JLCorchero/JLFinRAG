"""Reranker ``bge-reranker-v2-m3``, backends alternativos y conteo de pares (T2.6 / T3.0).

En el Mac (D10) ``torch``, ``transformers``, ``FlagEmbedding`` y ``onnxruntime`` no
están instalados: se importan de forma perezosa dentro de los métodos correspondientes
para que ``finrag.retrieval`` se importe y se teste sin ellos.
"""

from __future__ import annotations

import hashlib
import json
import logging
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

logger = logging.getLogger(__name__)

_ROBERTA_FAMILY_MODEL_TYPES = frozenset({"roberta", "xlm-roberta", "camembert", "xlm-roberta-xl"})
_UNBOUNDED_MODEL_MAX_LENGTH = 1_000_000


class Reranker(Protocol):
    """Interfaz de un reranker cross-encoder (``BgeReranker``, ``TransformersReranker``, etc.)."""

    model_name: str

    def load(self) -> None:
        """Carga pesos, tokenizer o sesión de forma explícita (opcional)."""
        return None

    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...

    def score_logits(self, query: str, passages: Sequence[str]) -> list[float]: ...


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


def _validate_logits(logits: list[float], expected_len: int) -> list[float]:
    """Valida longitud y finitud de los logits crudos del reranker."""
    if len(logits) != expected_len:
        raise RuntimeError(f"El reranker devolvió {len(logits)} logits para {expected_len} pasajes")
    for value in logits:
        if not math.isfinite(value):
            raise RuntimeError(f"Logit de reranker no finito: {value}")
    return logits


def _resolve_effective_max_length(
    requested: int,
    tokenizer: Any,
    config: Any | None = None,
    *,
    model_name: str = "",
) -> int:
    """Calcula ``min(requested, model_max_length, max_position_embeddings - 2 si aplica)``."""
    limits = [requested]
    tok_max = getattr(tokenizer, "model_max_length", None)
    if (
        isinstance(tok_max, int)
        and not isinstance(tok_max, bool)
        and 0 < tok_max < _UNBOUNDED_MODEL_MAX_LENGTH
    ):
        limits.append(tok_max)

    if config is not None:
        max_pos = getattr(config, "max_position_embeddings", None)
        if isinstance(max_pos, int) and not isinstance(max_pos, bool) and max_pos > 0:
            model_type = str(getattr(config, "model_type", "")).lower()
            if model_type in _ROBERTA_FAMILY_MODEL_TYPES and max_pos > 2:
                limits.append(max_pos - 2)
            else:
                limits.append(max_pos)

    effective = min(limits)
    if effective < requested:
        logger.warning(
            "max_length recortado de %d a %d para %s",
            requested,
            effective,
            model_name or "reranker",
        )
    return effective


def _validate_single_logit_config(config: Any | None, model_name: str) -> None:
    """Garantiza que el modelo ``AutoModelForSequenceClassification`` tenga 1 único logit."""
    if config is None:
        return
    num_labels = getattr(config, "num_labels", None)
    if num_labels is not None and num_labels != 1:
        raise ValueError(
            f"El modelo {model_name!r} tiene num_labels={num_labels}; "
            "se requiere un cross-encoder de 1 logit"
        )


def _validate_logits_shape(shape: tuple[int, ...], batch_len: int) -> None:
    """Valida que los logits tengan 1 dimensión de salida por pasaje."""
    if len(shape) == 2 and shape[1] != 1:
        raise RuntimeError(f"Se esperaba 1 logit por pasaje, pero la salida tiene forma {shape}")
    if len(shape) > 2:
        raise RuntimeError(f"Forma de logits inesperada para cross-encoder: {shape}")


def _compute_sha256(path: Path) -> str:
    """Calcula el digest SHA-256 hexadecimal de un fichero."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _is_hf_offline() -> bool:
    """Indica si Hugging Face Hub está en modo offline (``HF_HUB_OFFLINE=1``)."""
    env_flag = os.environ.get("HF_HUB_OFFLINE", "").strip().lower()
    if env_flag in {"1", "true", "yes", "on"}:
        return True
    try:
        from huggingface_hub.utils import is_offline_mode  # importación perezosa (D10)

        return bool(is_offline_mode())
    except ImportError:
        return False


def _hf_load_kwargs(revision: str | None) -> dict[str, Any]:
    """Construye argumentos comunes de ``from_pretrained`` para revisión y modo offline."""
    kwargs: dict[str, Any] = {}
    if revision is not None:
        kwargs["revision"] = revision
    if _is_hf_offline():
        kwargs["local_files_only"] = True
    return kwargs


def _resolve_hf_revision(model_name: str) -> str | None:
    """Obtiene el SHA del snapshot en Hugging Face Hub o ``None`` si no es accesible."""
    if _is_hf_offline():
        return None
    try:
        from huggingface_hub import HfApi  # importación perezosa (D10)

        info = HfApi().model_info(model_name)
        sha = getattr(info, "sha", None)
        return str(sha) if sha else None
    except Exception as exc:
        logger.debug("No se pudo resolver model_revision en HF para %s: %s", model_name, exc)
        return None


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
        revision: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.use_fp16 = use_fp16
        self.max_length = max_length
        self.batch_size = batch_size
        self.revision = revision
        self._model = None
        self._tokenizer = None

    def load(self) -> None:
        """Carga ``FlagReranker`` de forma explícita."""
        self._load()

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

            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_name, **_hf_load_kwargs(self.revision)
            )
        return self._tokenizer

    def score_logits(self, query: str, passages: Sequence[str]) -> list[float]:
        """Devuelve los logits crudos (sin sigmoide) de cada pasaje respecto a ``query``."""
        if not passages:
            return []

        pairs = [[query, passage] for passage in passages]
        raw = self._load().compute_score(pairs, normalize=False)

        es_escalar = isinstance(raw, numbers.Real) or getattr(raw, "ndim", None) == 0
        logits = [float(raw)] if es_escalar else [float(v) for v in raw]
        return _validate_logits(logits, len(passages))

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
        revision: str | None = None,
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
        self.revision = revision
        self._model: Any = None
        self._tokenizer: Any = None
        self._torch: Any = None
        self._resolved_device: str | None = None
        self._config: Any = None

    def load(self) -> None:
        """Carga tokenizer y modelo ``transformers`` de forma explícita."""
        self._load_tokenizer()
        self._load()

    def _load_tokenizer(self) -> Any:
        """Carga únicamente ``AutoTokenizer`` de forma perezosa (D10)."""
        if self._tokenizer is None:
            from transformers import AutoTokenizer  # importación perezosa (D10)

            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_name, **_hf_load_kwargs(self.revision)
            )
        return self._tokenizer

    def _load(self) -> tuple[Any, Any, str]:
        """Carga ``AutoModelForSequenceClassification`` y ``torch`` en modo eval (D10)."""
        if self._model is None or self._torch is None or self._resolved_device is None:
            import torch  # importación perezosa (D10)
            from transformers import AutoModelForSequenceClassification  # importación perezosa

            resolved = resolve_device(self.device)
            model = AutoModelForSequenceClassification.from_pretrained(
                self.model_name, **_hf_load_kwargs(self.revision)
            )
            _validate_single_logit_config(getattr(model, "config", None), self.model_name)
            if self.use_fp16 and resolved != "cpu":
                model = model.half()
            model = model.to(resolved)
            model.eval()
            self._model = model
            self._torch = torch
            self._resolved_device = resolved
            self._config = getattr(model, "config", None)
        return self._model, self._torch, self._resolved_device

    def score_logits(self, query: str, passages: Sequence[str]) -> list[float]:
        """Devuelve los logits crudos (fp32, sin sigmoide) manteniendo el orden original."""
        if not passages:
            return []

        tokenizer = self._load_tokenizer()
        model, torch_mod, device = self._load()
        eff_max_len = _resolve_effective_max_length(
            self.max_length,
            tokenizer,
            self._config,
            model_name=self.model_name,
        )
        ordered_indices = _order_passages_by_length(tokenizer, query, passages, eff_max_len)

        logits_out = [0.0] * len(passages)
        with torch_mod.inference_mode():
            for start in range(0, len(ordered_indices), self.batch_size):
                batch_indices = ordered_indices[start : start + self.batch_size]
                batch_passages = [passages[idx] for idx in batch_indices]
                inputs = tokenizer(
                    [query] * len(batch_passages),
                    batch_passages,
                    padding=True,
                    truncation=True,
                    max_length=eff_max_len,
                    return_tensors="pt",
                )
                inputs = {k: v.to(device) for k, v in inputs.items()}
                logits = model(**inputs).logits
                _validate_logits_shape(tuple(getattr(logits, "shape", ())), len(batch_indices))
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
                    logits_out[idx] = logit

        return _validate_logits(logits_out, len(passages))

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Puntúa cada pasaje respecto a ``query`` en ``[0, 1]`` manteniendo el orden original."""
        if not passages:
            return []
        scores = [_sigmoid(logit) for logit in self.score_logits(query, passages)]
        return _validate_scores(scores, len(passages))

    def count_overlength(
        self,
        query: str,
        passages: Sequence[str],
        *,
        max_length: int | None = None,
    ) -> int:
        """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
        if not passages:
            return 0
        tokenizer = self._load_tokenizer()
        limit = (
            _resolve_effective_max_length(
                self.max_length,
                tokenizer,
                self._config,
                model_name=self.model_name,
            )
            if max_length is None
            else max_length
        )
        return _count_overlength_with_tokenizer(tokenizer, query, passages, limit)


class OnnxInt8Reranker(Reranker):
    """Reranker ONNX Runtime con cuantización dinámica INT8 (``QuantType.QInt8``).

    Exporta el modelo con ``torch.onnx.export`` y lo cuantiza dinámicamente con
    ``onnxruntime.quantization.quantize_dynamic`` (``reduce_range=True`` como
    configuración portable para x86_64 con y sin VNNI), cacheando
    ``model_quantized.onnx`` y ``metadata.json`` en disco.
    """

    _OPSET: int = 17
    _REDUCE_RANGE: bool = True
    _WEIGHT_TYPE: str = "QInt8"
    _OP_TYPES: tuple[str, ...] = ("MatMul", "Gemm")

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        *,
        cache_dir: Path | None = None,
        max_length: int = 640,
        batch_size: int = 8,
        intra_op_num_threads: int | None = None,
        per_channel: bool = False,
        revision: str | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size debe ser >= 1")
        if max_length < 1:
            raise ValueError("max_length debe ser >= 1")
        if intra_op_num_threads is not None and intra_op_num_threads < 1:
            raise ValueError("intra_op_num_threads debe ser >= 1")
        self.model_name = model_name
        self.per_channel = per_channel
        self.revision = revision
        suffix = "-int8-pc" if per_channel else "-int8"
        base_cache = Path("data/models/onnx") / f"{_sanitize_slug(model_name)}{suffix}"
        self.cache_dir = base_cache if cache_dir is None else cache_dir
        self.max_length = max_length
        self.batch_size = batch_size
        self.intra_op_num_threads = intra_op_num_threads
        self._tokenizer: Any = None
        self._session: Any = None
        self._config: Any = None

    def load(self) -> None:
        """Carga tokenizer, configuración y sesión ONNX de forma explícita."""
        self._load_tokenizer()
        self._load_config()
        self._load_session()

    @property
    def quantized_model_path(self) -> Path:
        """Ruta al artefacto ONNX INT8 cacheado."""
        return self.cache_dir / "model_quantized.onnx"

    @property
    def metadata_path(self) -> Path:
        """Ruta al fichero ``metadata.json`` junto al artefacto ONNX."""
        return self.cache_dir / "metadata.json"

    def _expected_quant_config(self) -> dict[str, Any]:
        """Configuración de cuantización esperada en ``metadata.json``."""
        return {
            "per_channel": self.per_channel,
            "reduce_range": self._REDUCE_RANGE,
            "weight_type": self._WEIGHT_TYPE,
            "op_types": list(self._OP_TYPES),
        }

    def _load_tokenizer(self) -> Any:
        """Carga únicamente ``AutoTokenizer`` de forma perezosa (D10)."""
        if self._tokenizer is None:
            from transformers import AutoTokenizer  # importación perezosa (D10)

            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_name, **_hf_load_kwargs(self.revision)
            )
        return self._tokenizer

    def _load_config(self) -> Any | None:
        """Carga ``AutoConfig`` de forma perezosa y valida que sea de 1 logit (D10)."""
        if self._config is None:
            try:
                from transformers import AutoConfig  # importación perezosa (D10)
            except ImportError:
                return None
            cfg = AutoConfig.from_pretrained(self.model_name, **_hf_load_kwargs(self.revision))
            _validate_single_logit_config(cfg, self.model_name)
            self._config = cfg
        return self._config

    def _write_metadata(self, model_revision: str | None) -> None:
        """Escribe ``metadata.json`` atómicamente junto a ``model_quantized.onnx``."""
        import onnx
        import onnxruntime as ort
        import torch

        payload = {
            "model_name": self.model_name,
            "model_revision": model_revision,
            "opset": self._OPSET,
            "quant_config": self._expected_quant_config(),
            "versions": {
                "onnxruntime": ort.__version__,
                "onnx": onnx.__version__,
                "torch": torch.__version__,
            },
            "sha256": _compute_sha256(self.quantized_model_path),
        }
        tmp_meta = self.cache_dir / "metadata.json.tmp"
        tmp_meta.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_meta, self.metadata_path)

    def _export_and_quantize(self) -> None:
        """Exporta el modelo a ONNX fp32 y cuantiza a INT8 en subprocesos aislados.

        Separar exportación (PyTorch) y cuantización (ONNX Runtime) en subprocesos
        distintos evita que coexistan en RAM (~6-7 GB) y previene OOM en runners de
        7-8 GB.
        """
        _validate_single_logit_config(self._load_config(), self.model_name)

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        export_dir = self.cache_dir / "_tmp_export"
        export_dir.mkdir(parents=True, exist_ok=True)
        fp32_path = export_dir / "model_fp32.onnx"
        tmp_quant_path = self.cache_dir / "model_quantized.onnx.tmp"

        export_script = (
            "import sys, torch; "
            "from transformers import AutoModelForSequenceClassification, AutoTokenizer; "
            "model_name, out_path, opset = sys.argv[1], sys.argv[2], int(sys.argv[3]); "
            "rev = sys.argv[4] or None; "
            "offline = sys.argv[5] == '1'; "
            "hf_kw = {}\n"
            "if rev is not None: hf_kw['revision'] = rev\n"
            "if offline: hf_kw['local_files_only'] = True\n"
            "tok = AutoTokenizer.from_pretrained(model_name, **hf_kw); "
            "model = AutoModelForSequenceClassification.from_pretrained(model_name, **hf_kw); "
            "num_labels = getattr(model.config, 'num_labels', 1); "
            "assert num_labels == 1, f'num_labels={num_labels} != 1'; "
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
            "opset_version=opset, do_constant_folding=True, dynamo=False)"
        )
        quant_script = (
            "import sys; "
            "from onnxruntime.quantization import QuantType, quantize_dynamic; "
            "per_channel = sys.argv[3] == '1'; "
            "quantize_dynamic("
            "model_input=sys.argv[1], model_output=sys.argv[2], "
            "op_types_to_quantize=['MatMul', 'Gemm'], "
            "per_channel=per_channel, reduce_range=True, weight_type=QuantType.QInt8, "
            "extra_options={'DisableShapeInference': True})"
        )

        try:
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    export_script,
                    self.model_name,
                    str(fp32_path),
                    str(self._OPSET),
                    self.revision or "",
                    "1" if _is_hf_offline() else "0",
                ],
                check=True,
            )
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    quant_script,
                    str(fp32_path),
                    str(tmp_quant_path),
                    "1" if self.per_channel else "0",
                ],
                check=True,
            )
            os.replace(tmp_quant_path, self.quantized_model_path)
            recorded_rev = (
                self.revision
                if self.revision is not None
                else _resolve_hf_revision(self.model_name)
            )
            self._write_metadata(recorded_rev)
        finally:
            shutil.rmtree(export_dir, ignore_errors=True)
            if tmp_quant_path.exists():
                tmp_quant_path.unlink()

    def _validate_or_refresh_artifact(self) -> None:
        """Verifica artefacto ONNX y ``metadata.json``; reexporta o falla según proceda."""
        if not self.quantized_model_path.exists() or not self.metadata_path.exists():
            self._export_and_quantize()
            return

        try:
            metadata = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._export_and_quantize()
            return

        if not isinstance(metadata, dict):
            self._export_and_quantize()
            return

        expected_sha = metadata.get("sha256")
        actual_sha = _compute_sha256(self.quantized_model_path)
        if not isinstance(expected_sha, str) or actual_sha != expected_sha:
            raise RuntimeError(
                f"Checksum sha256 inválido para {self.quantized_model_path}: "
                f"esperado {expected_sha!r}, obtenido {actual_sha!r}"
            )

        config_mismatch = (
            metadata.get("model_name") != self.model_name
            or metadata.get("opset") != self._OPSET
            or metadata.get("quant_config") != self._expected_quant_config()
        )
        if self.revision is not None:
            revision_mismatch = metadata.get("model_revision") != self.revision
            if config_mismatch or revision_mismatch:
                logger.info(
                    "Metadatos ONNX desactualizados en %s (revisión fijada %s); reexportando.",
                    self.cache_dir,
                    self.revision,
                )
                self._export_and_quantize()
            return

        if config_mismatch:
            logger.info(
                "Metadatos ONNX desactualizados en %s; reexportando artefacto.",
                self.cache_dir,
            )
            self._export_and_quantize()
            return

        if not _is_hf_offline():
            remote_revision = _resolve_hf_revision(self.model_name)
            if remote_revision is not None and metadata.get("model_revision") != remote_revision:
                logger.warning(
                    "La revisión remota de %s (%s) difiere de la cacheada (%s); "
                    "se mantiene el artefacto local sin reexportar.",
                    self.model_name,
                    remote_revision,
                    metadata.get("model_revision"),
                )

    def _load_session(self) -> Any:
        """Carga la sesión de ONNX Runtime (validando metadata/sha256 y reexportando si falta)."""
        if self._session is None:
            import onnxruntime as ort  # importación perezosa (D10)

            self._validate_or_refresh_artifact()

            sess_options = ort.SessionOptions()
            if self.intra_op_num_threads is not None:
                sess_options.intra_op_num_threads = self.intra_op_num_threads
            sess_options.inter_op_num_threads = 1
            sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self._session = ort.InferenceSession(
                str(self.quantized_model_path),
                sess_options=sess_options,
                providers=["CPUExecutionProvider"],
            )
        return self._session

    def score_logits(self, query: str, passages: Sequence[str]) -> list[float]:
        """Devuelve los logits crudos (fp32, sin sigmoide) manteniendo el orden original."""
        if not passages:
            return []

        tokenizer = self._load_tokenizer()
        config = self._load_config()
        session = self._load_session()
        eff_max_len = _resolve_effective_max_length(
            self.max_length,
            tokenizer,
            config,
            model_name=self.model_name,
        )
        expected_inputs = {inp.name for inp in session.get_inputs()}
        ordered_indices = _order_passages_by_length(tokenizer, query, passages, eff_max_len)

        logits_out = [0.0] * len(passages)
        for start in range(0, len(ordered_indices), self.batch_size):
            batch_indices = ordered_indices[start : start + self.batch_size]
            batch_passages = [passages[idx] for idx in batch_indices]
            encoded = tokenizer(
                [query] * len(batch_passages),
                batch_passages,
                padding=True,
                truncation=True,
                max_length=eff_max_len,
                return_tensors="np",
            )
            feed = {
                name: np.asarray(encoded[name], dtype=np.int64)
                for name in expected_inputs
                if name in encoded
            }
            logits = np.asarray(session.run(["logits"], feed)[0], dtype=np.float32)
            _validate_logits_shape(logits.shape, len(batch_indices))
            logits_flat = logits.reshape(-1).tolist()
            if len(logits_flat) != len(batch_indices):
                raise RuntimeError(
                    f"El modelo ONNX devolvió {len(logits_flat)} logits para "
                    f"{len(batch_indices)} pasajes"
                )
            for idx, logit in zip(batch_indices, logits_flat, strict=True):
                logits_out[idx] = float(logit)

        return _validate_logits(logits_out, len(passages))

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Puntúa cada pasaje respecto a ``query`` en ``[0, 1]`` manteniendo el orden original."""
        if not passages:
            return []
        scores = [_sigmoid(logit) for logit in self.score_logits(query, passages)]
        return _validate_scores(scores, len(passages))

    def count_overlength(
        self,
        query: str,
        passages: Sequence[str],
        *,
        max_length: int | None = None,
    ) -> int:
        """Cuenta los pares cuyo total de tokens supera ``max_length`` usando solo el tokenizer."""
        if not passages:
            return 0
        tokenizer = self._load_tokenizer()
        limit = (
            _resolve_effective_max_length(
                self.max_length,
                tokenizer,
                self._load_config(),
                model_name=self.model_name,
            )
            if max_length is None
            else max_length
        )
        return _count_overlength_with_tokenizer(tokenizer, query, passages, limit)


def build_reranker(
    settings: RetrievalSettings,
    *,
    backend: str | None = None,
    model_name: str | None = None,
    device: str | None = None,
    max_length: int | None = None,
    batch_size: int | None = None,
    threads: int | None = None,
    per_channel: bool | None = None,
    revision: str | None = None,
) -> Reranker:
    """Construye el reranker según ``settings.reranker_backend`` (o ``backend`` explícito)."""
    selected = settings.reranker_backend if backend is None else backend
    effective_model = settings.reranker_model if model_name is None else model_name
    effective_device = settings.embed_device if device is None else device
    effective_max_length = settings.rerank_max_length if max_length is None else max_length
    effective_batch_size = settings.rerank_batch_size if batch_size is None else batch_size
    effective_per_channel = settings.onnx_per_channel if per_channel is None else per_channel
    effective_revision = settings.reranker_revision if revision is None else revision

    if selected == "flag":
        return BgeReranker(
            model_name=effective_model,
            device=effective_device,
            use_fp16=settings.use_fp16,
            max_length=effective_max_length,
            batch_size=effective_batch_size,
            revision=effective_revision,
        )
    if selected == "transformers":
        return TransformersReranker(
            model_name=effective_model,
            device=effective_device,
            use_fp16=settings.use_fp16,
            max_length=effective_max_length,
            batch_size=effective_batch_size,
            revision=effective_revision,
        )
    if selected == "onnx-int8":
        suffix = "-int8-pc" if effective_per_channel else "-int8"
        cache_dir = settings.onnx_cache_dir / f"{_sanitize_slug(effective_model)}{suffix}"
        effective_threads = settings.onnx_threads if threads is None else threads
        return OnnxInt8Reranker(
            model_name=effective_model,
            cache_dir=cache_dir,
            max_length=effective_max_length,
            batch_size=effective_batch_size,
            intra_op_num_threads=effective_threads,
            per_channel=effective_per_channel,
            revision=effective_revision,
        )
    raise ValueError(f"Backend de reranker no soportado: {selected!r}")
