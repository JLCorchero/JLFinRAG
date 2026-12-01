"""Caché en disco de los embeddings del corpus (``.npz``, escritura atómica)."""

from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
import zipfile
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from finrag.contracts.legal import UnitType
from finrag.retrieval.embedder import EmbeddedText


def subset_tag(exclude_unit_types: frozenset[UnitType]) -> str:
    """Identificador corto del subconjunto de ``UnitType`` indexado (6 hex)."""
    ordenados = ",".join(sorted(t.value for t in exclude_unit_types))
    return hashlib.sha256(ordenados.encode("utf-8")).hexdigest()[:6]


def corpus_embedding_key(
    chunks_sha256: str,
    model_name: str,
    precision: str,
    doc_max_length: int,
    subset: str,
) -> str:
    """Clave determinista de la caché de embeddings del corpus (16 hex)."""
    material = f"{chunks_sha256}|{model_name}|{precision}|{doc_max_length}|{subset}|v1"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def save_embeddings(
    path: Path,
    chunk_ids: Sequence[str],
    embeddings: Sequence[EmbeddedText],
) -> None:
    """Guarda los embeddings en ``.npz`` con escritura atómica (temp + ``os.replace``)."""
    if len(chunk_ids) != len(embeddings):
        raise ValueError("chunk_ids y embeddings deben tener la misma longitud")

    dense = np.asarray([e.dense for e in embeddings], dtype=np.float32)
    offsets = [0]
    indices: list[int] = []
    values: list[float] = []
    for emb in embeddings:
        if len(emb.sparse_indices) != len(emb.sparse_values):
            raise ValueError("sparse_indices y sparse_values deben tener la misma longitud")
        indices.extend(emb.sparse_indices)
        values.extend(emb.sparse_values)
        offsets.append(len(indices))

    np_indices = np.asarray(indices, dtype=np.int64)
    np_values = np.asarray(values, dtype=np.float32)
    np_offsets = np.asarray(offsets, dtype=np.int64)

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            np.savez(
                f,
                chunk_ids=np.asarray(list(chunk_ids), dtype=np.str_),
                dense=dense,
                offsets=np_offsets,
                indices=np_indices,
                values=np_values,
            )
        os.replace(tmp_name, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_name)
        raise


def load_embeddings(path: Path, expected_chunk_ids: Sequence[str]) -> list[EmbeddedText]:
    """Carga los embeddings y valida integridad, formas, finitud y ``chunk_ids``.

    Lanza ``ValueError`` si el fichero está corrupto, contiene arrays ``object``,
    faltan claves, las dimensiones/offsets son inválidos o los ids no coinciden
    1 a 1 y en orden con ``expected_chunk_ids``.
    """
    try:
        with np.load(path, allow_pickle=False) as datos:
            guardados = [str(c) for c in datos["chunk_ids"]]
            esperados = list(expected_chunk_ids)
            if guardados != esperados:
                raise ValueError(
                    "los chunk_ids guardados no coinciden con los esperados "
                    f"(guardados={len(guardados)}, esperados={len(esperados)})"
                )

            n = len(esperados)
            dense = datos["dense"]
            if dense.ndim != 2 or dense.shape[0] != n:
                raise ValueError(
                    f"forma inválida para 'dense': {dense.shape}, se esperaba ({n}, dim)"
                )
            if not np.all(np.isfinite(dense)):
                raise ValueError("'dense' contiene valores no finitos (NaN o Inf)")

            offsets_arr = datos["offsets"]
            indices_arr = datos["indices"]
            values_arr = datos["values"]
            if offsets_arr.ndim != 1 or len(offsets_arr) != n + 1:
                raise ValueError(
                    f"longitud inválida para 'offsets': {len(offsets_arr)}, se esperaba {n + 1}"
                )
            if indices_arr.ndim != 1 or values_arr.ndim != 1 or len(indices_arr) != len(values_arr):
                raise ValueError("'indices' y 'values' deben ser 1D y tener la misma longitud")
            if not np.all(np.isfinite(values_arr)):
                raise ValueError("'values' contiene valores no finitos (NaN o Inf)")
            if np.any(values_arr <= 0):
                raise ValueError(
                    "'values' debe contener solo valores estrictamente positivos (> 0)"
                )

            offsets = [int(o) for o in offsets_arr]
            if offsets[0] != 0 or offsets[-1] != len(indices_arr):
                raise ValueError(
                    f"límites inválidos en 'offsets': inicio={offsets[0]}, fin={offsets[-1]}, "
                    f"len(indices)={len(indices_arr)}"
                )
            for i in range(n):
                if offsets[i] > offsets[i + 1]:
                    raise ValueError(f"'offsets' no es monótono no decreciente en índice {i}")

            indices = [int(i) for i in indices_arr]
            values = [float(v) for v in values_arr]
    except FileNotFoundError:
        raise
    except (KeyError, OSError, EOFError, zipfile.BadZipFile, ValueError) as exc:
        raise ValueError(f"caché de embeddings inválida ({path}): {exc}") from exc

    embeddings: list[EmbeddedText] = []
    for i, fila in enumerate(dense):
        inicio, fin = offsets[i], offsets[i + 1]
        embeddings.append(
            EmbeddedText(
                dense=tuple(float(v) for v in fila),
                sparse_indices=tuple(indices[inicio:fin]),
                sparse_values=tuple(values[inicio:fin]),
            )
        )
    return embeddings
