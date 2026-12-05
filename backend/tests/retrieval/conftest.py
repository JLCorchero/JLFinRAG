"""Fixtures compartidos de aislamiento de entorno para ``tests/retrieval``."""

from __future__ import annotations

import pytest

_SETTINGS_ENV = (
    "QDRANT_URL",
    "QDRANT_API_KEY",
    "QDRANT_TIMEOUT_S",
    "QDRANT_COLLECTION_ALIAS",
    "EMBEDDING_MODEL",
    "RERANKER_MODEL",
    "RERANKER_BACKEND",
    "ONNX_CACHE_DIR",
    "ONNX_THREADS",
    "EMBED_DEVICE",
    "USE_FP16",
    "TOP_K_CANDIDATES",
    "TOP_K_FINAL",
    "RRF_K",
    "RERANK_MAX_LENGTH",
    "RERANK_BATCH_SIZE",
    "EMBED_BATCH_SIZE",
    "RERANK_TAU",
    "INDEX_SCOPE_VARIANT",
)


@pytest.fixture(autouse=True)
def _aislar_entorno_retrieval(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    """Elimina las variables de ``RetrievalSettings`` para no depender del entorno."""
    preserve_qdrant = request.node.get_closest_marker("qdrant") is not None
    for var in _SETTINGS_ENV:
        if preserve_qdrant and var in ("QDRANT_URL", "QDRANT_API_KEY"):
            continue
        monkeypatch.delenv(var, raising=False)
