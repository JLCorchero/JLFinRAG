"""Configuración de la capa de recuperación leída desde variables de entorno o ``.env``."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RetrievalSettings(BaseSettings):
    """Ajustes de Qdrant, embeddings y reranker (sin prefijo en las variables).

    Las cadenas vacías de ``QDRANT_API_KEY`` y ``RERANK_TAU`` se tratan como
    ``None`` para que ``.env`` pueda dejar esos campos en blanco (Docker local y
    τ pendiente de calibrar en la Fase 4).
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_timeout_s: float = Field(default=60.0, gt=0, allow_inf_nan=False)
    qdrant_collection_alias: str = "finrag_chunks"

    embedding_model: str = "BAAI/bge-m3"
    # Default ADR-004 (rev. Fase 4): bge-reranker-v2-m3 onnx-int8, lote 2, 512 tokens, top-k 10.
    # Perfil rápido: RERANKER_MODEL=cross-encoder/mmarco-mMiniLMv2-L12-H384-v1,
    # RERANKER_BACKEND=transformers (τ = 0.2765 en eval/config/tau.json).
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_revision: str | None = None
    reranker_backend: Literal["flag", "transformers", "onnx-int8"] = "onnx-int8"
    onnx_cache_dir: Path = Path("data/models/onnx")
    onnx_threads: int | None = Field(default=None, ge=1)
    torch_threads: int | None = Field(default=None, ge=1)
    onnx_per_channel: bool = False
    embed_device: Literal["auto", "cpu", "mps", "cuda"] = "auto"
    use_fp16: bool = False

    top_k_candidates: int = Field(default=10, ge=1, le=99)
    top_k_final: int = Field(default=5, ge=1, le=99)
    rrf_k: int = Field(default=60, ge=1)
    rerank_max_length: int = Field(default=512, ge=1)
    rerank_batch_size: int = Field(default=2, ge=1)
    embed_batch_size: int = Field(default=8, ge=1)
    rerank_tau: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    index_scope_variant: bool = False

    @field_validator("qdrant_url", mode="before")
    @classmethod
    def _blank_qdrant_url_to_default(cls, value: object) -> object:
        """Convierte una cadena vacía (o solo espacios) en ``http://localhost:6333``."""
        if isinstance(value, str) and value.strip() == "":
            return "http://localhost:6333"
        return value

    @field_validator(
        "qdrant_api_key", "rerank_tau", "reranker_revision", "torch_threads", mode="before"
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """Convierte las cadenas vacías (o solo espacios) en ``None``."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @model_validator(mode="after")
    def _check_top_k_relationship(self) -> Self:
        """Garantiza ``1 <= top_k_final <= top_k_candidates <= 99``."""
        if self.top_k_final > self.top_k_candidates:
            raise ValueError("top_k_final debe ser <= top_k_candidates")
        return self


def configure_torch_determinism(num_threads: int | None = None) -> None:
    """Configura hilos y algoritmos deterministas de PyTorch para el proceso."""
    try:
        import torch
    except ImportError:
        return

    if num_threads is not None:
        torch.set_num_threads(num_threads)
    # PyTorch solo permite fijar interop_threads antes de inicializar trabajo paralelo.
    with contextlib.suppress(RuntimeError):
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True, warn_only=True)
