"""Pruebas del contrato HTTP de ``POST /api/query`` (T5.2)."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from finrag.api import app as app_module
from finrag.api.app import create_app
from finrag.api.deps import ApiDeps
from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import (
    AbstentionReason,
    AnswerStatus,
    FinRAGResponse,
)
from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from tests.contracts.factories import make_response, make_trace

QUERY = "¿Qué exige DORA en el art. 19?"
SERVICE_DETAIL = "Servicio de recuperación no disponible temporalmente"


def _response_for(query: str, **overrides) -> FinRAGResponse:
    return make_response(query=query, retrieval_trace=make_trace(query=query), **overrides)


def test_query_valida_y_devuelve_la_respuesta_del_motor(fake_deps: ApiDeps, fake_engine) -> None:
    """Una consulta válida devuelve el contrato completo del motor sin alterarlo."""
    expected = _response_for(QUERY)
    fake_engine.response = expected

    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/query", json={"query": QUERY})

    assert response.status_code == 200
    result = FinRAGResponse.model_validate(response.json())
    assert result.status == expected.status
    assert result.answer == expected.answer
    assert result.citations == expected.citations
    assert fake_engine.requests == [QueryRequest(query=QUERY)]


@pytest.mark.parametrize(
    "body",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "x" * 2001},
        {"query": QUERY, "unexpected": "extra"},
        {"query": QUERY, "mode": "not-a-mode"},
    ],
    ids=["vacía", "espacios", "longitud", "campo-extra", "modo-inválido"],
)
def test_query_invalida_devuelve_422_sin_llamar_al_motor(
    body: dict[str, object], fake_deps: ApiDeps, fake_engine
) -> None:
    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/query", json=body)

    assert response.status_code == 422
    assert fake_engine.requests == []


def test_query_transfiere_modo_y_filtros_sin_alterarlos(fake_deps: ApiDeps, fake_engine) -> None:
    body = {
        "query": QUERY,
        "mode": "dense",
        "filters": {"normas": [Norma.DORA.value]},
    }

    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/query", json=body)

    assert response.status_code == 200
    expected_request = QueryRequest(
        query=QUERY,
        mode=RetrievalMode.DENSE,
        filters=QueryFilters(normas=[Norma.DORA]),
    )
    assert fake_engine.requests == [expected_request]


def test_query_abstencion_del_motor_se_devuelve_sin_transformar(
    fake_deps: ApiDeps, fake_engine
) -> None:
    expected = _response_for(
        QUERY,
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.PROVIDER_ERROR,
    )
    fake_engine.response = expected

    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/query", json={"query": QUERY})

    assert response.status_code == 200
    result = FinRAGResponse.model_validate(response.json())
    assert result.status is AnswerStatus.ABSTAINED
    assert result.abstention_reason is AbstentionReason.PROVIDER_ERROR


@pytest.mark.parametrize("error", [RuntimeError("qdrant caído"), ConnectionError("sin conexión")])
def test_fallo_del_motor_devuelve_503_sin_datos_de_usuario(
    error: Exception, fake_deps: ApiDeps, fake_engine, caplog: pytest.LogCaptureFixture
) -> None:
    private_query = "CONSULTA_PRIVADA_98173"
    fake_engine.error = error
    caplog.set_level(logging.ERROR)

    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/query", json={"query": private_query})

    assert response.status_code == 503
    assert response.json() == {"detail": SERVICE_DETAIL}
    assert private_query not in response.text
    assert str(error) not in response.text
    assert private_query not in caplog.text


def test_query_serializa_llamadas_concurrentes_al_motor(fake_deps: ApiDeps) -> None:
    """Dos peticiones simultáneas nunca ejecutan el motor en paralelo."""

    class MeasuringEngine:
        def __init__(self) -> None:
            self.guard = threading.Lock()
            self.active = 0
            self.max_active = 0

        def answer(self, request: QueryRequest) -> FinRAGResponse:
            with self.guard:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
            time.sleep(0.1)
            with self.guard:
                self.active -= 1
            return _response_for(request.query)

    engine = MeasuringEngine()
    deps = ApiDeps(fake_deps.health, fake_deps.manifest_path, fake_deps.reports_dir, engine)
    with TestClient(create_app(deps)) as client, ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda number: client.post(
                    "/api/query", json={"query": f"consulta concurrente {number}"}
                ),
                range(2),
            )
        )

    assert [response.status_code for response in responses] == [200, 200]
    assert engine.max_active == 1


def test_lifespan_usa_factoría_y_cierra_dependencias(monkeypatch, fake_deps: ApiDeps) -> None:
    calls: list[Path] = []
    closed: list[bool] = []

    def build(repo_root: Path, *, tracer_provider=None):
        calls.append(repo_root)
        return fake_deps, lambda: closed.append(True)

    monkeypatch.setattr(app_module, "build_production_deps", build)
    with TestClient(create_app()) as client:
        assert client.get("/api/health").status_code == 200

    assert calls == [app_module.REPO_ROOT]
    assert closed == [True]


def test_lifespan_con_deps_inyectadas_no_llama_a_la_factoría(
    monkeypatch, fake_deps: ApiDeps
) -> None:
    def fail_if_called(*args, **kwargs):
        pytest.fail("No se debe construir la factoría con dependencias inyectadas")

    monkeypatch.setattr(app_module, "build_production_deps", fail_if_called)
    with TestClient(create_app(fake_deps)) as client:
        assert client.get("/api/health").status_code == 200


def test_openapi_query_incluye_respuestas_422_y_503(fake_deps: ApiDeps) -> None:
    operation = create_app(fake_deps).openapi()["paths"].get("/api/query", {})

    assert "post" in operation
    assert {"422", "503"} <= set(operation["post"]["responses"])
