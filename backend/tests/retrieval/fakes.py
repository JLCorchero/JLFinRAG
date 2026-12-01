"""Dobles deterministas para los tests de la capa de recuperación (Fase 2)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import Literal

from finrag.retrieval.embedder import EmbeddedText, Embedder

_SPARSE_VOCAB_SIZE = 30_000
_WORD_RE = re.compile(r"[a-záéíóúüñ0-9]+")


def _stable_token_index(word: str) -> int:
    """Índice disperso determinista (estable entre procesos) para una palabra."""
    return int(hashlib.sha256(word.encode("utf-8")).hexdigest(), 16) % _SPARSE_VOCAB_SIZE


class FakeEmbedder(Embedder):
    """Doble determinista para tests (sin red ni pesos).

    El denso deriva del ``sha256`` del texto y se normaliza a norma L2 = 1. El
    disperso usa los ids de las palabras alfanuméricas en minúsculas (hash estable
    mod 30 000) con peso ``1/n``. Un texto sin palabras devuelve disperso vacío.
    """

    model_name = "fake-embedder"
    precision: Literal["fp32", "fp16"] = "fp32"
    doc_max_length = 1024

    def __init__(self, dim: int = 16) -> None:
        self.dim = dim

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]:
        return [self._encode(text) for text in texts]

    def encode_query(self, text: str) -> EmbeddedText:
        return self._encode(text)

    def _encode(self, text: str) -> EmbeddedText:
        return EmbeddedText(
            dense=self._dense(text),
            sparse_indices=self._sparse_indices(text),
            sparse_values=self._sparse_values(text),
        )

    def _dense(self, text: str) -> tuple[float, ...]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vector = [digest[i % len(digest)] / 255.0 for i in range(self.dim)]
        norma = sum(v * v for v in vector) ** 0.5
        if norma == 0.0:
            return tuple(vector)
        return tuple(v / norma for v in vector)

    def _sparse_indices(self, text: str) -> tuple[int, ...]:
        indices = sorted({_stable_token_index(w) for w in _WORD_RE.findall(text.lower())})
        return tuple(indices)

    def _sparse_values(self, text: str) -> tuple[float, ...]:
        n = len(self._sparse_indices(text))
        if n == 0:
            return ()
        return (1.0 / n,) * n


class FakeReranker:
    """Doble determinista del reranker (proporción de palabras de la consulta en el pasaje)."""

    model_name = "fake-reranker"

    def load(self) -> None:
        return None

    def score_logits(self, query: str, passages: Sequence[str]) -> list[float]:
        return self.score(query, passages)

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        query_words = set(_WORD_RE.findall(query.lower()))
        if not query_words:
            return [0.0] * len(passages)
        scores: list[float] = []
        for passage in passages:
            passage_words = set(_WORD_RE.findall(passage.lower()))
            scores.append(len(query_words & passage_words) / len(query_words))
        return scores


__all__ = ["FakeEmbedder", "FakeReranker"]
