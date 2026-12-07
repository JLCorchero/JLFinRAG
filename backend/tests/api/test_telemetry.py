"""Criterios T5.3 CA10-CA12 para el montaje y ciclo de vida de telemetría API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from finrag.api import app as app_module
from finrag.api import telemetry as telemetry_module
from finrag.api.app import create_app
from finrag.api.deps import ApiDeps
from tests.observability.support import make_engine


def _make_tracing() -> tuple[TracerProvider, InMemorySpanExporter]:
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def test_ca10_post_query_encadena_http_y_finrag_answer(fake_deps: ApiDeps) -> None:
    provider, exporter = _make_tracing()
    engine, _, _, _ = make_engine(tracer_provider=provider)
    deps = ApiDeps(fake_deps.health, fake_deps.manifest_path, fake_deps.reports_dir, engine)

    try:
        with TestClient(create_app(deps, tracer_provider=provider)) as client:
            response = client.post("/api/query", json={"query": "consulta de trazas"})

        spans = exporter.get_finished_spans()
        by_name = {span.name: span for span in spans}
        assert response.status_code == 200
        assert "POST /api/query" in by_name
        assert "finrag.answer" in by_name
        http_span = by_name["POST /api/query"]
        root = by_name["finrag.answer"]
        # FastAPI interpone spans propios (p. ej. fastapi.endpoint): basta con que
        # finrag.answer sea descendiente del span HTTP.
        by_id = {span.context.span_id: span for span in spans}
        ancestor = root.parent
        ancestor_ids = []
        while ancestor is not None:
            ancestor_ids.append(ancestor.span_id)
            parent_span = by_id.get(ancestor.span_id)
            ancestor = parent_span.parent if parent_span is not None else None
        assert http_span.context.span_id in ancestor_ids
        assert root.context.trace_id == http_span.context.trace_id
    finally:
        provider.shutdown()


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1:9/v1/traces"])
def test_ca11_build_provider_usa_sdk_y_no_toca_el_global(monkeypatch, endpoint) -> None:
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", endpoint)
    global_type_before = type(trace.get_tracer_provider()).__name__
    try:
        provider = telemetry_module.build_tracer_provider()
    except NotImplementedError:
        provider = None

    assert isinstance(provider, TracerProvider)
    assert type(trace.get_tracer_provider()).__name__ == global_type_before
    if provider is not None:
        provider.shutdown()


@pytest.mark.parametrize(
    "endpoint",
    [pytest.param(None, id="sin-variable"), pytest.param("", id="variable-vacia")],
)
def test_ca11_provider_sdk_sin_endpoint(monkeypatch, endpoint) -> None:
    if endpoint is None:
        monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT", raising=False)
    else:
        monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", endpoint)
    global_type_before = type(trace.get_tracer_provider()).__name__
    try:
        provider = telemetry_module.build_tracer_provider()
    except NotImplementedError:
        provider = None

    assert isinstance(provider, TracerProvider)
    assert type(trace.get_tracer_provider()).__name__ == global_type_before
    if provider is not None:
        provider.shutdown()


def test_ca12_provider_de_produccion_se_inyecta_y_se_cierra_una_vez(
    monkeypatch, fake_deps: ApiDeps
) -> None:
    class SpyProvider(TracerProvider):
        def __init__(self) -> None:
            super().__init__()
            self.shutdown_calls = 0

        def shutdown(self) -> None:
            self.shutdown_calls += 1
            super().shutdown()

    provider = SpyProvider()
    created: list[TracerProvider] = []
    received: list[TracerProvider | None] = []

    def build_provider() -> TracerProvider:
        created.append(provider)
        return provider

    def build_deps(repo_root, *, tracer_provider=None):
        received.append(tracer_provider)
        return fake_deps, lambda: None

    monkeypatch.setattr(app_module, "build_tracer_provider", build_provider)
    monkeypatch.setattr(app_module, "build_production_deps", build_deps)
    try:
        with TestClient(create_app()) as client:
            assert client.get("/api/health").status_code == 200

        assert created == [provider]
        assert received == [provider]
        assert provider.shutdown_calls == 1
    finally:
        if provider.shutdown_calls == 0:
            provider.shutdown()

    injected = SpyProvider()
    with TestClient(create_app(fake_deps, tracer_provider=injected)) as client:
        assert client.get("/api/health").status_code == 200
    assert injected.shutdown_calls == 0
    injected.shutdown()
