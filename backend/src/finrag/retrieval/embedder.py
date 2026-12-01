"""Embedder denso + disperso ``bge-m3`` (Fase 2, T2.3).

En el Mac (D10) ``torch`` y ``FlagEmbedding`` no están instalados: se importan de
forma perezosa, únicamente dentro de los métodos que cargan el modelo, para que
``finrag.retrieval`` se importe y se pruebe sin ellos.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class EmbeddedText:
    """Texto embebido: vector denso (norma L2 = 1) y vector disperso.

    ``sparse_indices`` está ordenado ascendentemente y sin duplicados (puede ser
    vacío); ``sparse_values`` tiene la misma longitud y solo valores > 0.
    """

    dense: tuple[float, ...]
    sparse_indices: tuple[int, ...]
    sparse_values: tuple[float, ...]


class Embedder(Protocol):
    """Interfaz de un embedder (implementada por ``BgeM3Embedder`` y ``FakeEmbedder``)."""

    model_name: str
    dim: int
    precision: Literal["fp32", "fp16"]
    doc_max_length: int

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]: ...
    def encode_query(self, text: str) -> EmbeddedText: ...


def resolve_device(setting: str) -> str:
    """Resuelve ``"auto"`` al mejor dispositivo disponible; el resto se devuelve tal cual.

    Importa ``torch`` de forma perezosa para no necesitarlo en el Mac (D10).
    """
    if setting != "auto":
        return setting
    import torch  # importación perezosa (D10)

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class BgeM3Embedder(Embedder):
    """Embedder ``BAAI/bge-m3`` (denso + disperso) sobre ``FlagEmbedding``.

    Carga el modelo de forma perezosa en el primer ``encode``. Los documentos se
    codifican con ``max_length=1024`` y las consultas con ``512``.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        device: str = "auto",
        use_fp16: bool = False,
        batch_size: int = 8,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.use_fp16 = use_fp16
        self.batch_size = batch_size
        self.dim = 1024  # bge-m3 produce 1024 dimensiones densas
        self.doc_max_length = 1024
        self._query_max_length = 512
        self._model = None

    @property
    def precision(self) -> Literal["fp32", "fp16"]:
        """Precisión declarada (influye en la clave de caché del corpus)."""
        if resolve_device(self.device) == "cpu":
            return "fp32"
        return "fp16" if self.use_fp16 else "fp32"

    def _load(self):
        """Carga el ``BGEM3FlagModel`` (importación perezosa de FlagEmbedding, D10)."""
        if self._model is None:
            from FlagEmbedding import BGEM3FlagModel  # importación perezosa (D10)

            self._model = BGEM3FlagModel(
                self.model_name,
                use_fp16=self.use_fp16,
                devices=[resolve_device(self.device)],
                batch_size=self.batch_size,
                query_max_length=self._query_max_length,
                passage_max_length=self.doc_max_length,
                return_dense=True,
                return_sparse=True,
                return_colbert_vecs=False,
            )
        return self._model

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]:
        """Codifica una secuencia de documentos (``max_length=1024``)."""
        if not texts:
            return []
        salida = self._load().encode(
            list(texts),
            batch_size=self.batch_size,
            max_length=self.doc_max_length,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        return self._to_embedded_texts(salida)

    def encode_query(self, text: str) -> EmbeddedText:
        """Codifica una consulta (``max_length=512``)."""
        salida = self._load().encode(
            [text],
            batch_size=self.batch_size,
            max_length=self._query_max_length,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        return self._to_embedded_texts(salida)[0]

    def _to_embedded_texts(self, salida: dict) -> list[EmbeddedText]:
        """Convierte la salida de ``BGEM3FlagModel.encode`` a ``EmbeddedText``."""
        dense_vecs = salida["dense_vecs"]
        lexical_weights = salida["lexical_weights"]
        resultados: list[EmbeddedText] = []
        for fila_densa, pesos in zip(dense_vecs, lexical_weights, strict=True):
            dense_tuple = tuple(float(v) for v in fila_densa)
            if len(dense_tuple) != self.dim:
                raise ValueError(
                    f"dimensión densa inesperada: {len(dense_tuple)}, se esperaba {self.dim}"
                )
            if not all(math.isfinite(v) for v in dense_tuple):
                raise ValueError("vector denso contiene valores no finitos (NaN o Inf)")

            indices: list[int] = []
            valores: list[float] = []
            for clave, peso in pesos.items():
                peso_float = float(peso)
                if not math.isfinite(peso_float):
                    raise ValueError("peso disperso no finito (NaN o Inf)")
                if peso_float <= 0:
                    continue
                indices.append(int(clave))
                valores.append(peso_float)
            ordenados = sorted(zip(indices, valores, strict=True))
            resultados.append(
                EmbeddedText(
                    dense=dense_tuple,
                    sparse_indices=tuple(i for i, _ in ordenados),
                    sparse_values=tuple(v for _, v in ordenados),
                )
            )
        return resultados
