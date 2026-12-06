"""Dobles de API compartidos por los tests de T5.1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from finrag.api.deps import ApiDeps
from finrag.contracts.api import HealthResponse


class FakeHealthProbe:
    """Probe controlable para probar la API sin infraestructura externa."""

    def __init__(self, response: HealthResponse) -> None:
        self.response = response

    def check(self) -> HealthResponse:
        return self.response


@pytest.fixture
def healthy_response() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.0.1",
        qdrant_ok=True,
        collection_points=12,
        embedding_model="BAAI/bge-m3",
        reranker_model="BAAI/bge-reranker-v2-m3",
        llm_primary="gemini-3.8-flash",
        llm_active_provider="groq",
    )


@pytest.fixture
def degraded_response() -> HealthResponse:
    return HealthResponse(
        status="degraded",
        version="0.0.1",
        qdrant_ok=False,
        collection_points=None,
        embedding_model="BAAI/bge-m3",
        reranker_model="BAAI/bge-reranker-v2-m3",
        llm_primary="gemini-3.8-flash",
        llm_active_provider=None,
    )


@pytest.fixture
def fake_deps(tmp_path: Path, healthy_response: HealthResponse) -> ApiDeps:
    return ApiDeps(
        health=FakeHealthProbe(healthy_response),
        manifest_path=tmp_path / "manifest.yaml",
        reports_dir=tmp_path / "reports",
    )


@pytest.fixture
def fake_qdrant_client() -> Any:
    class Client:
        def __init__(self, points_count: int = 12) -> None:
            self.points_count = points_count

        def get_collection(self, collection_name: str) -> Any:
            return type("CollectionInfo", (), {"points_count": self.points_count})()

    return Client
