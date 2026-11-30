"""Tests unitarios para ``finrag.contracts.api`` y exportaciones públicas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from finrag.contracts import (
    HealthResponse,
    LLMClaim,
    MetricCI,
    QueryRequest,
    normalize_claim,
    render_answer,
    strict_json_schema,
)
from finrag.contracts.retrieval import RetrievalMode

from .factories import make_health_response, make_query_request


def test_public_exports_are_available() -> None:
    """Comprueba que las nuevas utilidades y modelos se exportan desde ``finrag.contracts``."""
    assert callable(render_answer)
    assert callable(normalize_claim)
    assert callable(strict_json_schema)
    assert MetricCI(low=0.1, high=0.2).low == 0.1
    assert HealthResponse.__name__ == "HealthResponse"
    assert LLMClaim.__name__ == "LLMClaim"


def test_query_request_validation() -> None:
    """Valida longitud, espacios y valores por defecto en ``QueryRequest``."""
    req = make_query_request()
    assert req.mode is RetrievalMode.HYBRID_RERANK
    assert req.filters.normas == []

    req_max = make_query_request(query="a" * 2000)
    assert len(req_max.query) == 2000

    for bad_query in ("", "   ", "a" * 2001):
        with pytest.raises(ValidationError) as exc_info:
            make_query_request(query=bad_query)
        assert exc_info.value.errors()[0]["loc"] == ("query",)

    with pytest.raises(ValidationError) as extra_exc:
        QueryRequest(query="Consulta válida", inesperado="x")  # type: ignore[call-arg]
    assert extra_exc.value.errors()[0]["type"] == "extra_forbidden"


def test_health_response_validation() -> None:
    """Valida invariantes de ``HealthResponse`` (estado vs Qdrant, contadores y cadenas)."""
    ok = make_health_response()
    assert ok.status == "ok" and ok.qdrant_ok is True

    degraded = make_health_response(
        status="degraded",
        qdrant_ok=False,
        collection_points=None,
        llm_active_provider=None,
    )
    assert degraded.status == "degraded"

    with pytest.raises(ValidationError):
        make_health_response(status="ok", qdrant_ok=False)

    with pytest.raises(ValidationError):
        make_health_response(status="ok", qdrant_ok=False, collection_points=None)

    with pytest.raises(ValidationError):
        make_health_response(status="ok", collection_points=0)

    with pytest.raises(ValidationError):
        make_health_response(status="ok", collection_points=None)

    with pytest.raises(ValidationError):
        make_health_response(status="ok", llm_active_provider=None)

    with pytest.raises(ValidationError):
        make_health_response(status="degraded", qdrant_ok=False, collection_points=0)

    degraded_empty_qdrant = make_health_response(
        status="degraded",
        qdrant_ok=True,
        collection_points=0,
        llm_active_provider=None,
    )
    assert degraded_empty_qdrant.status == "degraded"

    with pytest.raises(ValidationError) as pts_exc:
        make_health_response(collection_points=-1)
    assert pts_exc.value.errors()[0]["loc"] == ("collection_points",)

    for field_name in ("version", "embedding_model", "reranker_model", "llm_primary"):
        with pytest.raises(ValidationError) as str_exc:
            make_health_response(**{field_name: "   "})
        assert str_exc.value.errors()[0]["loc"] == (field_name,)

    with pytest.raises(ValidationError) as prov_exc:
        make_health_response(llm_active_provider="   ")
    assert prov_exc.value.errors()[0]["loc"] == ("llm_active_provider",)
