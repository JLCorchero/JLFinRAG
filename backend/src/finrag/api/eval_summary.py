"""Carga de filas del resumen del ablation."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from finrag.contracts.eval import AblationRow, EvalReport, EvalReportSummary


def load_ablation_rows(manifest_path: Path, reports_dir: Path) -> list[AblationRow]:
    """Lee las filas en orden y solo adjunta informes FINAL válidos."""
    raw: Any = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("filas"), list):
        raise ValueError("El manifiesto debe incluir una lista 'filas'.")

    rows: list[AblationRow] = []
    for item in raw["filas"]:
        if not isinstance(item, dict):
            raise ValueError("Cada fila del manifiesto debe ser un mapeo YAML.")

        report: EvalReportSummary | None = None
        run_id = item.get("run_id")
        if run_id is not None:
            report_path = reports_dir / f"{run_id}.json"
            try:
                full_report = EvalReport.model_validate_json(
                    report_path.read_text(encoding="utf-8")
                )
                report = EvalReportSummary.model_validate(
                    full_report.model_dump(exclude={"per_case"})
                )
            except (OSError, UnicodeError, ValueError, ValidationError):
                report = None

        rows.append(
            AblationRow(
                nivel=item["nivel"],
                fila=item["fila"],
                etiqueta=item["etiqueta"],
                nota=item.get("nota"),
                status="final" if report is not None else "incompleta",
                report=report,
            )
        )
    return rows
