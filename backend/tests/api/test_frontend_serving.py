"""Pruebas del servicio estático y fallback SPA de la aplicación."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from finrag.api import app as app_module
from finrag.api.app import create_app
from finrag.api.deps import ApiDeps


@pytest.fixture
def frontend_build(tmp_path: Path) -> Path:
    """Crea un build mínimo con una página y un recurso estático verificables."""
    assets = tmp_path / "assets"
    assets.mkdir()
    (tmp_path / "index.html").write_text(
        "<!doctype html><title>FinRAG de prueba</title>", encoding="utf-8"
    )
    (assets / "app.js").write_text("console.log('finrag-test');", encoding="utf-8")
    return tmp_path


def test_raiz_con_accept_html_devuelve_index(frontend_build: Path, fake_deps: ApiDeps) -> None:
    with TestClient(create_app(fake_deps, frontend_dir=frontend_build)) as client:
        response = client.get("/", headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert response.text == "<!doctype html><title>FinRAG de prueba</title>"


def test_ruta_de_cliente_con_accept_html_usa_fallback_spa(
    frontend_build: Path, fake_deps: ApiDeps
) -> None:
    with TestClient(create_app(fake_deps, frontend_dir=frontend_build)) as client:
        response = client.get("/normativa/dora/articulo-19", headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert response.text == "<!doctype html><title>FinRAG de prueba</title>"


def test_assets_existentes_se_sirven_y_los_ausentes_devuelven_404(
    frontend_build: Path, fake_deps: ApiDeps
) -> None:
    with TestClient(create_app(fake_deps, frontend_dir=frontend_build)) as client:
        existing = client.get("/assets/app.js")
        missing = client.get("/assets/inexistente.js")

    assert existing.status_code == 200
    assert existing.text == "console.log('finrag-test');"
    assert missing.status_code == 404


@pytest.mark.parametrize("headers", [{}, {"Accept": "text/html"}], ids=["sin-html", "html"])
def test_ruta_api_desconocida_no_usa_fallback_spa(
    headers: dict[str, str], frontend_build: Path, fake_deps: ApiDeps
) -> None:
    with TestClient(create_app(fake_deps, frontend_dir=frontend_build)) as client:
        response = client.get("/api/no-existe", headers=headers)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": "Not Found"}
    assert "FinRAG de prueba" not in response.text


def test_rutas_api_existentes_conservan_prioridad_y_post_query(
    frontend_build: Path, fake_deps: ApiDeps, healthy_response, fake_engine
) -> None:
    with TestClient(create_app(fake_deps, frontend_dir=frontend_build)) as client:
        health = client.get("/api/health", headers={"Accept": "text/html"})
        query = client.post("/api/query", json={"query": "¿Qué exige DORA?"})

    assert health.status_code == 200
    assert health.json()["status"] == healthy_response.status
    assert "FinRAG de prueba" not in health.text
    assert query.status_code == 200
    assert fake_engine.requests[-1].query == "¿Qué exige DORA?"


@pytest.mark.parametrize("directory_kind", ["none", "missing", "without-index"])
def test_sin_build_frontend_la_app_arranca_y_raiz_devuelve_404(
    directory_kind: str, tmp_path: Path, fake_deps: ApiDeps, monkeypatch
) -> None:
    monkeypatch.delenv("FINRAG_FRONTEND_DIR", raising=False)
    frontend_dir = None
    if directory_kind == "missing":
        frontend_dir = tmp_path / "no-existe"
    elif directory_kind == "without-index":
        frontend_dir = tmp_path

    with TestClient(create_app(fake_deps, frontend_dir=frontend_dir)) as client:
        response = client.get("/", headers={"Accept": "text/html"})

    assert response.status_code == 404
    assert "text/html" not in response.headers.get("content-type", "")


@pytest.mark.parametrize("configured", [True, False], ids=["directorio-configurado", "vacio"])
def test_produccion_resuelve_frontend_desde_entorno(
    configured: bool,
    frontend_build: Path,
    fake_deps: ApiDeps,
    monkeypatch,
) -> None:
    monkeypatch.setattr(app_module, "build_tracer_provider", lambda: None)

    def build_fake_deps(*args, **kwargs):
        return fake_deps, None

    monkeypatch.setattr(app_module, "build_production_deps", build_fake_deps)
    if configured:
        monkeypatch.setenv("FINRAG_FRONTEND_DIR", str(frontend_build))
    else:
        monkeypatch.setenv("FINRAG_FRONTEND_DIR", "")

    with TestClient(create_app()) as client:
        response = client.get("/", headers={"Accept": "text/html"})

    assert response.status_code == (200 if configured else 404)
    if configured:
        assert response.text == "<!doctype html><title>FinRAG de prueba</title>"


def test_frontend_no_altera_el_esquema_openapi(frontend_build: Path, fake_deps: ApiDeps) -> None:
    schema_without_frontend = create_app(fake_deps).openapi()
    schema_with_frontend = create_app(fake_deps, frontend_dir=frontend_build).openapi()

    assert schema_with_frontend == schema_without_frontend
