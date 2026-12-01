"""Reranker ``bge-reranker-v2-m3`` y conteo de pares sobre ``max_length`` (Fase 2, T2.6).

En el Mac (D10) ``torch``, ``transformers`` y ``FlagEmbedding`` no están instalados:
se importan de forma perezosa dentro de los métodos correspondientes para que
``finrag.retrieval`` se importe y se teste sin ellos.
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Sequence
from typing import Protocol

from finrag.retrieval.embedder import resolve_device


class Reranker(Protocol):
    """Interfaz de un reranker cross-encoder (``BgeReranker`` y ``FakeReranker``)."""

    model_name: str

    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


class BgeReranker(Reranker):
    """Reranker ``BAAI/bge-reranker-v2-m3`` sobre ``FlagEmbedding.FlagReranker``.

    Carga el modelo de forma perezosa en el primer ``score`` con pasajes no vacíos.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "auto",
        use_fp16: bool = False,
        max_length: int = 512,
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

        if len(scores) != len(passages):
            raise RuntimeError(
                f"El reranker devolvió {len(scores)} puntuaciones para {len(passages)} pasajes"
            )

        for value in scores:
            if not math.isfinite(value) or not (0.0 <= value <= 1.0):
                raise RuntimeError(f"Puntuación de reranker inválida (fuera de [0, 1]): {value}")

        return scores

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

        limit = self.max_length if max_length is None else max_length
        tokenizer = self._load_tokenizer()
        encoded = tokenizer(
            [query] * len(passages),
            list(passages),
            truncation=False,
            add_special_tokens=True,
        )
        return sum(1 for ids in encoded["input_ids"] if len(ids) > limit)
