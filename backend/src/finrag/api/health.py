"""Probe de salud de Qdrant y de la configuración de generación."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from finrag import __version__
from finrag.contracts.api import HealthResponse
from finrag.generation.config import GenerationSettings
from finrag.retrieval.config import RetrievalSettings


class QdrantHealthProbe:
    """Comprueba Qdrant y resume la configuración activa sin llamar al LLM."""

    def __init__(
        self,
        client: Any,
        collection_alias: str,
        retrieval_settings: RetrievalSettings,
        generation_settings: GenerationSettings,
    ) -> None:
        self.client = client
        self.collection_alias = collection_alias
        self.retrieval_settings = retrieval_settings
        self.generation_settings = generation_settings

    def check(self) -> HealthResponse:
        """Comprueba Qdrant y devuelve estado degradado ante fallos de infraestructura."""
        try:
            collection = self.client.get_collection(collection_name=self.collection_alias)
            collection_points = collection.points_count
            qdrant_ok = True
        except Exception:
            collection_points = None
            qdrant_ok = False

        try:
            active_provider = self._active_provider()
        except Exception:
            active_provider = None

        fields = {
            "version": __version__,
            "qdrant_ok": qdrant_ok,
            "collection_points": collection_points,
            "embedding_model": self.retrieval_settings.embedding_model,
            "reranker_model": self.retrieval_settings.reranker_model,
            "llm_primary": self.generation_settings.llm_primary,
            "llm_active_provider": active_provider,
        }
        try:
            return HealthResponse(status="ok", **fields)
        except ValidationError:
            return HealthResponse(status="degraded", **fields)

    def _active_provider(self) -> str | None:
        """Devuelve el primer proveedor ordenado que tiene una clave no vacía."""
        keys = {
            "groq": self.generation_settings.groq_api_key,
            "gemini": self.generation_settings.gemini_api_key,
            "openrouter": self.generation_settings.openrouter_api_key,
        }
        for provider in self.generation_settings.provider_order:
            key = keys.get(provider.casefold())
            if key is not None and key.get_secret_value().strip():
                return provider.casefold()
        return None
