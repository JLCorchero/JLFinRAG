"""Pruebas de carga y publicación del resumen del ablation (T5.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from backend.tests.contracts.factories import make_eval_report
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from finrag.api.app import create_app
from finrag.api.deps import ApiDeps
from finrag.api.eval_summary import load_ablation_rows
from finrag.contracts.eval import AblationRow

from .conftest import FakeHealthProbe

REPO_ROOT = Path(__file__).resolve().parents[3]


def _manifest(rows: list[dict[str, object]]) -> str:
    return yaml.safe_dump({"filas": rows}, sort_keys=False, allow_unicode=True)


def _row(fila: str, run_id: str | None) -> dict[str, object]:
    return {
        "nivel": "A",
        "fila": fila,
        "etiqueta": f"Fila {fila}",
        "nota": None,
        "run_id": run_id,
    }


def test_load_ablation_rows_respeta_orden_y_marca_informes_invalidos(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    runs = reports / "runs"
    runs.mkdir()
    final_report = make_eval_report(run_id="run-final")
    (reports / "run-final.json").write_text(final_report.model_dump_json(), encoding="utf-8")
    (runs / "run-only-in-runs.json").write_text(final_report.model_dump_json(), encoding="utf-8")
    (reports / "broken.json").write_text("{no es json", encoding="utf-8")
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        _manifest(
            [
                _row("A1", "run-final"),
                _row("A2", None),
                _row("A3", "run-only-in-runs"),
                _row("A4", "broken"),
            ]
        ),
        encoding="utf-8",
    )

    rows = load_ablation_rows(manifest, reports)

    assert [row.fila for row in rows] == ["A1", "A2", "A3", "A4"]
    assert [row.status for row in rows] == ["final", "incompleta", "incompleta", "incompleta"]
    assert rows[0].report is not None
    assert rows[0].report.run_id == "run-final"
    assert all(row.report is None for row in rows[1:])
    assert "per_case" not in rows[0].model_dump(mode="json")["report"]


def test_load_ablation_rows_manifiesto_inexistente_lanza(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_ablation_rows(tmp_path / "missing.yaml", tmp_path / "reports")


def test_load_ablation_rows_yaml_invalido_lanza(tmp_path: Path) -> None:
    manifest = tmp_path / "invalid.yaml"
    manifest.write_text("filas: [", encoding="utf-8")
    with pytest.raises(yaml.YAMLError):
        load_ablation_rows(manifest, tmp_path / "reports")


def test_eval_summary_real_todas_las_filas_finales_y_sin_per_case(tmp_path: Path) -> None:
    deps = ApiDeps(
        health=FakeHealthProbe(
            # La ruta de summary no usa la probe; se entrega un objeto compatible.
            make_eval_report_health_response()
        ),
        manifest_path=REPO_ROOT / "eval/config/ablation_manifest.yaml",
        reports_dir=REPO_ROOT / "eval/reports",
    )
    with TestClient(create_app(deps)) as client:
        response = client.get("/api/eval/summary")
    assert response.status_code == 200
    rows = TypeAdapter(list[AblationRow]).validate_python(response.json())
    assert rows
    assert all(row.status == "final" for row in rows)
    assert all(row.report is not None for row in rows)
    assert all("per_case" not in json.dumps(row.model_dump(mode="json")) for row in rows)


def make_eval_report_health_response():
    """Construye una respuesta de salud válida para la dependencia no invocada."""
    from finrag.contracts.api import HealthResponse

    return HealthResponse(
        status="degraded",
        version="0.0.1",
        qdrant_ok=False,
        collection_points=None,
        embedding_model="test",
        reranker_model="test",
        llm_primary="test",
        llm_active_provider=None,
    )
