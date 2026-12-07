"""Pruebas del endpoint y probe de salud (T5.1)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import SecretStr, TypeAdapter

from finrag.api import app as app_module
from finrag.api.app import create_app
from finrag.api.deps import ApiDeps
from finrag.api.health import QdrantHealthProbe
from finrag.contracts.api import HealthResponse
from finrag.generation.config import GenerationSettings
from finrag.retrieval.config import RetrievalSettings

from .conftest import FakeHealthProbe


def test_app_inyectada_no_crea_cliente_qdrant(monkeypatch, fake_deps: ApiDeps) -> None:
    """La factoría no conecta a Qdrant cuando sus dependencias ya están inyectadas."""

    def fail_if_created(*args, **kwargs):
        raise AssertionError("No debe construirse QdrantClient con dependencias inyectadas")

    monkeypatch.setattr(app_module, "QdrantClient", fail_if_created)
    with TestClient(create_app(fake_deps)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200


def test_health_endpoint_sano_devuelve_200_y_health_response(healthy_response, fake_deps):
    fake_deps = ApiDeps(
        FakeHealthProbe(healthy_response), fake_deps.manifest_path, fake_deps.reports_dir
    )
    with TestClient(create_app(fake_deps)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    result = TypeAdapter(HealthResponse).validate_python(response.json())
    assert result.status == "ok"
    assert result.qdrant_ok is True
    assert result.collection_points == 12
    assert result.llm_active_provider == "groq"


def test_health_endpoint_degradado_no_devuelve_500(degraded_response, fake_deps):
    fake_deps = ApiDeps(
        FakeHealthProbe(degraded_response), fake_deps.manifest_path, fake_deps.reports_dir
    )
    with TestClient(create_app(fake_deps)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    result = TypeAdapter(HealthResponse).validate_python(response.json())
    assert result.status == "degraded"
    assert result.qdrant_ok is False
    assert result.collection_points is None


def _settings() -> tuple[RetrievalSettings, GenerationSettings]:
    retrieval = RetrievalSettings(
        _env_file=None,
        embedding_model="embedding-test",
        reranker_model="reranker-test",
    )
    generation = GenerationSettings(
        _env_file=None,
        llm_primary="model-test",
        provider_order=["groq", "gemini", "openrouter"],
        groq_api_key=None,
        gemini_api_key=None,
        openrouter_api_key=None,
    )
    return retrieval, generation


def test_qdrant_health_probe_fallo_de_cliente_se_degrada() -> None:
    class BrokenClient:
        def get_collection(self, collection_name: str):
            raise ConnectionError("qdrant offline")

    retrieval, generation = _settings()
    result = QdrantHealthProbe(BrokenClient(), "finrag_chunks", retrieval, generation).check()
    assert result.status == "degraded"
    assert result.qdrant_ok is False
    assert result.collection_points is None


def test_qdrant_health_probe_coleccion_vacia_es_degradada(fake_qdrant_client) -> None:
    retrieval, generation = _settings()
    result = QdrantHealthProbe(
        fake_qdrant_client(points_count=0), "finrag_chunks", retrieval, generation
    ).check()
    assert result.status == "degraded"
    assert result.qdrant_ok is True
    assert result.collection_points == 0


def test_qdrant_health_probe_sin_claves_no_informa_proveedor_activo(fake_qdrant_client) -> None:
    retrieval, generation = _settings()
    result = QdrantHealthProbe(
        fake_qdrant_client(points_count=12), "finrag_chunks", retrieval, generation
    ).check()
    assert result.llm_active_provider is None
    assert result.status == "degraded"
    assert result.embedding_model == "embedding-test"
    assert result.reranker_model == "reranker-test"
    assert result.llm_primary == "model-test"


def test_qdrant_health_probe_elige_primer_proveedor_configurado(fake_qdrant_client) -> None:
    retrieval, generation = _settings()
    generation = GenerationSettings(
        _env_file=None,
        llm_primary="model-test",
        provider_order=["gemini", "groq", "openrouter"],
        groq_api_key=SecretStr("groq-test-key"),
        gemini_api_key=SecretStr("gemini-test-key"),
        openrouter_api_key=None,
    )
    result = QdrantHealthProbe(
        fake_qdrant_client(points_count=12), "finrag_chunks", retrieval, generation
    ).check()
    assert result.status == "ok"
    assert result.qdrant_ok is True
    assert result.collection_points == 12
    assert result.llm_active_provider == "gemini"


def test_health_endpoint_usa_status_y_campos_exactos(fake_deps: ApiDeps) -> None:
    with TestClient(create_app(fake_deps)) as client:
        result = client.get("/api/health").json()
    assert result == {
        "status": "ok",
        "version": "0.0.1",
        "qdrant_ok": True,
        "collection_points": 12,
        "embedding_model": "BAAI/bge-m3",
        "reranker_model": "BAAI/bge-reranker-v2-m3",
        "llm_primary": "gemini-3.8-flash",
        "llm_active_provider": "groq",
    }
