"""Probe de salud de Qdrant y de la configuración de generación."""

from __future__ import annotations

from typing import Any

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
        """Devuelve un estado degradado temporal hasta implementar el probe real."""
        return HealthResponse(
            status="degraded",
            version="0.0.1",
            qdrant_ok=False,
            collection_points=None,
            embedding_model=self.retrieval_settings.embedding_model,
            reranker_model=self.retrieval_settings.reranker_model,
            llm_primary=self.generation_settings.llm_primary,
            llm_active_provider=None,
        )
