"""Tests del control de coherencia de configuración de evaluación sin LLM (T5.0).

Entrega 1: tests en rojo. Cada test debe fallar por aserción, no por importación.
Los informes válidos se copian de ``eval/reports/`` (informes reales FINAL) para no
inventar campos del contrato ``EvalReport``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import yaml
from eval.consistency import check_config_consistency

from finrag.retrieval.config import RetrievalSettings

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_REPORTS_DIR = REPO_ROOT / "eval" / "reports"
REAL_TAU_PATH = REPO_ROOT / "eval" / "config" / "tau.json"
REAL_MANIFEST_PATH = REPO_ROOT / "eval" / "config" / "ablation_manifest.yaml"
REAL_REPORT_SOURCE = REAL_REPORTS_DIR / "test_dense_max_20261203T201347Z_687106.json"

DEFAULT_KEY = "bge-reranker-v2-m3_onnx-int8"
DEFAULT_MODEL = "BAAI/bge-reranker-v2-m3"
DEFAULT_BACKEND = "onnx-int8"


def _tau_payload(
    *,
    default: str = DEFAULT_KEY,
    reranker_model: str = DEFAULT_MODEL,
    reranker_backend: str = DEFAULT_BACKEND,
    include_default_entry: bool = True,
) -> dict[str, Any]:
    rerankers: dict[str, Any] = {}
    if include_default_entry:
        rerankers[DEFAULT_KEY] = {
            "reranker_model": reranker_model,
            "reranker_backend": reranker_backend,
            "tau": 0.1212,
        }
    rerankers["mmarco-mminilmv2-l12-h384-v1_transformers"] = {
        "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "reranker_backend": "transformers",
        "tau": 0.2764,
    }
    return {"frozen_at": "2026-12-02", "default": default, "rerankers": rerankers}


def _write_tau(tmp_path: Path, payload: dict[str, Any]) -> Path:
    path = tmp_path / "tau.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _row(fila: str, etiqueta: str, run_id: str | None, nivel: str = "A") -> dict[str, Any]:
    return {"nivel": nivel, "fila": fila, "etiqueta": etiqueta, "run_id": run_id, "nota": "test"}


def _write_manifest(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    path = tmp_path / "ablation_manifest.yaml"
    path.write_text(yaml.safe_dump({"filas": rows, "notas": []}), encoding="utf-8")
    return path


def _copy_final_report(reports_dir: Path, run_id: str) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REAL_REPORT_SOURCE, reports_dir / f"{run_id}.json")


def _run_check(
    *,
    tau_path: Path,
    manifest_path: Path,
    reports_dir: Path,
    model: str = DEFAULT_MODEL,
    backend: str = DEFAULT_BACKEND,
) -> list[str]:
    return check_config_consistency(
        tau_path=tau_path,
        manifest_path=manifest_path,
        reports_dir=reports_dir,
        default_reranker_model=model,
        default_reranker_backend=backend,
    )


def _setup_valid(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Configuración coherente: tau válido, manifiesto de dos filas y dos informes FINAL."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    _copy_final_report(reports_dir, "run_a")
    _copy_final_report(reports_dir, "run_b")
    manifest_path = _write_manifest(
        tmp_path,
        [
            _row("A1", "Dense solo", "run_a"),
            _row("A2", "Híbrido", "run_b"),
        ],
    )
    return tau_path, manifest_path, reports_dir


# --- CA1: default de tau.json coherente con los defaults de RetrievalSettings ---


def test_ca1_default_ausente_en_rerankers_se_reporta(tmp_path: Path) -> None:
    """CA1 (negativo): ``default`` no existe en ``rerankers`` -> problema que nombra la clave."""
    _, manifest_path, reports_dir = _setup_valid(tmp_path)
    tau_path = _write_tau(
        tmp_path, _tau_payload(default="clave-inexistente", include_default_entry=False)
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert "clave-inexistente" in problemas[0]


def test_ca1_default_con_backend_distinto_se_reporta(tmp_path: Path) -> None:
    """CA1 (negativo): la entrada default tiene otro ``reranker_backend`` que el servido."""
    _, manifest_path, reports_dir = _setup_valid(tmp_path)
    tau_path = _write_tau(tmp_path, _tau_payload(reranker_backend="transformers"))

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert DEFAULT_KEY in problemas[0]
    assert "transformers" in problemas[0]


def test_ca1_default_con_modelo_distinto_se_reporta(tmp_path: Path) -> None:
    """CA1 (negativo): la entrada default tiene otro ``reranker_model`` que el servido."""
    _, manifest_path, reports_dir = _setup_valid(tmp_path)
    tau_path = _write_tau(tmp_path, _tau_payload(reranker_model="BAAI/bge-reranker-base"))

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert DEFAULT_KEY in problemas[0]
    assert "BAAI/bge-reranker-base" in problemas[0]


# --- CA2: informes FINAL para cada run_id del manifiesto ---


def test_ca2_run_id_sin_informe_se_reporta(tmp_path: Path) -> None:
    """CA2 (negativo): ``run_id`` del manifiesto sin ``reports_dir/<run_id>.json``."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    _copy_final_report(reports_dir, "run_a")
    manifest_path = _write_manifest(
        tmp_path,
        [_row("A1", "Dense", "run_a"), _row("A2", "Híbrido", "run_fantasma")],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert "run_fantasma" in problemas[0]


def test_ca2_run_id_solo_en_runs_no_final_se_reporta(tmp_path: Path) -> None:
    """CA2 (negativo): el informe solo existe en ``reports_dir/runs/`` (NO FINAL)."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    _copy_final_report(reports_dir / "runs", "run_no_final")
    manifest_path = _write_manifest(tmp_path, [_row("A1", "Dense", "run_no_final")])

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert "run_no_final" in problemas[0]


def test_ca2_informe_json_invalido_se_reporta(tmp_path: Path) -> None:
    """CA2 (negativo): el informe existe pero no es JSON válido."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    (reports_dir / "run_roto.json").write_text("{no es json", encoding="utf-8")
    manifest_path = _write_manifest(tmp_path, [_row("A1", "Dense", "run_roto")])

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert "run_roto" in problemas[0]


def test_ca2_json_que_no_es_evalreport_se_reporta(tmp_path: Path) -> None:
    """CA2 (negativo): JSON válido pero que no cumple ``EvalReport`` (p. ej. objeto vacío)."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    (reports_dir / "run_vacio.json").write_text("{}", encoding="utf-8")
    manifest_path = _write_manifest(tmp_path, [_row("A1", "Dense", "run_vacio")])

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 1
    assert "run_vacio" in problemas[0]


def test_ca2_run_id_nulo_no_es_problema_aqui(tmp_path: Path) -> None:
    """CA2 (borde): ``run_id: null`` no es problema en T5.0 (lo trata T5.1)."""
    tau_path, _, reports_dir = _setup_valid(tmp_path)
    manifest_path = _write_manifest(
        tmp_path,
        [_row("A1", "Dense solo", "run_a"), _row("A2", "Pendiente", None)],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert problemas == []


# --- CA3: unicidad de fila (global) y de etiqueta (por nivel) ---


def test_ca3_fila_duplicada_se_reporta(tmp_path: Path) -> None:
    """CA3 (negativo): dos filas con el mismo identificador ``fila``."""
    tau_path, _, reports_dir = _setup_valid(tmp_path)
    manifest_path = _write_manifest(
        tmp_path,
        [_row("A1", "Dense solo", "run_a"), _row("A1", "Otra etiqueta", "run_b")],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert problemas
    assert all("A1" in p for p in problemas)


def test_ca3_etiqueta_duplicada_en_mismo_nivel_se_reporta(tmp_path: Path) -> None:
    """CA3 (negativo): misma ``etiqueta`` dentro del mismo ``nivel``."""
    tau_path, _, reports_dir = _setup_valid(tmp_path)
    manifest_path = _write_manifest(
        tmp_path,
        [
            _row("A1", "Etiqueta repetida", "run_a", nivel="A"),
            _row("A2", "Etiqueta repetida", "run_b", nivel="A"),
        ],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert problemas
    assert all("Etiqueta repetida" in p for p in problemas)


def test_ca3_misma_etiqueta_en_niveles_distintos_no_es_problema(tmp_path: Path) -> None:
    """CA3 (borde): la misma ``etiqueta`` en niveles distintos es válida."""
    tau_path, _, reports_dir = _setup_valid(tmp_path)
    manifest_path = _write_manifest(
        tmp_path,
        [
            _row("A1", "Híbrido", "run_a", nivel="A"),
            _row("B1", "Híbrido", "run_b", nivel="B"),
        ],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert problemas == []


# --- CA4 y positivo completo en tmp_path ---


def test_ca4_cada_problema_nombra_el_elemento_concreto(tmp_path: Path) -> None:
    """CA4: con varios fallos a la vez, cada problema nombra su run_id o fila."""
    tau_path = _write_tau(tmp_path, _tau_payload())
    reports_dir = tmp_path / "reports"
    _copy_final_report(reports_dir, "run_ok")
    manifest_path = _write_manifest(
        tmp_path,
        [
            _row("A1", "Uno", "run_ok"),
            _row("A2", "Dos", "run_fantasma_1"),
            _row("A3", "Tres", "run_fantasma_2"),
        ],
    )

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert len(problemas) == 2
    assert any("run_fantasma_1" in p for p in problemas)
    assert any("run_fantasma_2" in p for p in problemas)
    assert all(isinstance(p, str) and p for p in problemas)


def test_caso_positivo_completo_en_tmp_path_no_reporta_nada(tmp_path: Path) -> None:
    """Positivo: tau coherente, informes FINAL presentes, filas y etiquetas únicas."""
    tau_path, manifest_path, reports_dir = _setup_valid(tmp_path)

    problemas = _run_check(tau_path=tau_path, manifest_path=manifest_path, reports_dir=reports_dir)

    assert problemas == []


# --- CA5: integración sobre el repo real, sin red ni modelos ---


def test_ca5_repo_real_es_coherente() -> None:
    """CA5: la configuración servida del repo real no tiene problemas (sin red, < 1 s)."""
    model_default = RetrievalSettings.model_fields["reranker_model"].default
    backend_default = RetrievalSettings.model_fields["reranker_backend"].default

    problemas = check_config_consistency(
        tau_path=REAL_TAU_PATH,
        manifest_path=REAL_MANIFEST_PATH,
        reports_dir=REAL_REPORTS_DIR,
        default_reranker_model=model_default,
        default_reranker_backend=backend_default,
    )

    assert problemas == []
