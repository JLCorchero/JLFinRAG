"""Pruebas del contrato OpenAPI congelado (T5.1)."""

from __future__ import annotations

import json
from pathlib import Path

from finrag.api.app import create_app
from finrag.api.deps import ApiDeps

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_openapi_snapshot(fake_deps: ApiDeps) -> None:
    schema = create_app(fake_deps).openapi()
    assert "/api/query" in schema["paths"]
    assert "/api/health" in schema["paths"]
    assert "/api/eval/summary" in schema["paths"]
    snapshot_path = REPO_ROOT / "docs/api/openapi.json"
    assert snapshot_path.exists(), (
        "Falta docs/api/openapi.json; ejecuta make openapi. "
        "El cambio del snapshot se escala a Opus 5.5."
    )
    serialized = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    assert snapshot_path.read_text(encoding="utf-8") == serialized, (
        "El contrato OpenAPI difiere del snapshot; ejecuta make openapi. "
        "El cambio del snapshot se escala a Opus 5.5."
    )


def test_rutas_desconocidas_devuelven_404(fake_deps: ApiDeps) -> None:
    from fastapi.testclient import TestClient

    with TestClient(create_app(fake_deps)) as client:
        response = client.get("/api/no-existe")
    assert response.status_code == 404


def test_openapi_titulo_y_version(fake_deps: ApiDeps) -> None:
    schema = create_app(fake_deps).openapi()
    assert schema["info"]["title"] == "FinRAG API"
    assert schema["info"]["version"] == "0.0.1"


def test_metodo_no_permitido_devuelve_405(fake_deps: ApiDeps) -> None:
    from fastapi.testclient import TestClient

    with TestClient(create_app(fake_deps)) as client:
        response = client.post("/api/health")
    assert response.status_code == 405
