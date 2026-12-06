"""Tests del contrato de ``GET /api/eval/summary`` (ADR-005 D2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from finrag.contracts.eval import AblationRow, EvalReport, EvalReportSummary
from finrag.contracts.retrieval import RetrievalMode

from .factories import make_eval_report

REPO_ROOT = Path(__file__).resolve().parents[3]


def _summary_from(report: EvalReport) -> EvalReportSummary:
    return EvalReportSummary.model_validate(report.model_dump(exclude={"per_case"}))


def test_eval_report_hereda_del_resumen() -> None:
    """``EvalReport`` es un ``EvalReportSummary`` con ``per_case`` (sin duplicar campos)."""
    assert issubclass(EvalReport, EvalReportSummary)
    assert "per_case" not in EvalReportSummary.model_fields
    assert set(EvalReport.model_fields) - set(EvalReportSummary.model_fields) == {"per_case"}


def test_resumen_conserva_metricas_y_no_serializa_per_case() -> None:
    report = make_eval_report()
    summary = _summary_from(report)
    data = json.loads(summary.model_dump_json())
    assert "per_case" not in data
    assert summary.retrieval == report.retrieval
    assert summary.n_cases == report.n_cases
    assert summary.tau == report.tau


@pytest.mark.parametrize(
    ("mode", "overrides", "fragmento"),
    [
        (RetrievalMode.HYBRID_RERANK, {"tau": None}, "tau"),
        (RetrievalMode.HYBRID_RERANK, {"reranker_model": None}, "reranker_model"),
        (RetrievalMode.DENSE, {"tau": 0.5}, "tau"),
        (RetrievalMode.HYBRID, {"reranker_backend": "onnx-int8"}, "reranker_backend"),
    ],
)
def test_resumen_aplica_invariantes_de_modo(
    mode: RetrievalMode, overrides: dict[str, object], fragmento: str
) -> None:
    """Las reglas de modo/τ/reranker viven en el resumen, no solo en ``EvalReport``."""
    base = _summary_from(make_eval_report(mode=mode)).model_dump()
    base.update(overrides)
    with pytest.raises(ValidationError, match=fragmento):
        EvalReportSummary.model_validate(base)


def test_resumen_rechaza_juez_igual_al_generador() -> None:
    base = _summary_from(make_eval_report()).model_dump()
    base.update(
        generator_provider="groq",
        judge_provider="groq",
        llm_model="openai/gpt-oss-20b",
        judge_llm_model="openai/gpt-oss-20b",
    )
    with pytest.raises(ValidationError, match="distinto"):
        EvalReportSummary.model_validate(base)


def test_reranker_backend_opcional_y_valido_en_hybrid_rerank() -> None:
    sin_backend = make_eval_report()
    assert sin_backend.reranker_backend is None
    con_backend = make_eval_report(reranker_backend="onnx-int8")
    assert con_backend.reranker_backend == "onnx-int8"


def test_reranker_backend_vacio_rechazado() -> None:
    with pytest.raises(ValidationError):
        make_eval_report(reranker_backend="   ")


def test_informes_reales_siguen_validando() -> None:
    """Los informes FINAL ya publicados (sin ``reranker_backend``) no se invalidan."""
    reports = sorted((REPO_ROOT / "eval" / "reports").glob("test_*.json"))
    assert reports, "no hay informes FINAL en eval/reports/"
    for path in reports:
        report = EvalReport.model_validate_json(path.read_text(encoding="utf-8"))
        assert report.reranker_backend is None, path.name


def test_ablation_row_final_con_resumen() -> None:
    summary = _summary_from(make_eval_report())
    row = AblationRow(
        nivel="B",
        fila="B4",
        etiqueta="Híbrido + bge onnx-int8",
        nota=None,
        status="final",
        report=summary,
    )
    assert row.report is not None
    assert row.report.run_id == summary.run_id


def test_ablation_row_incompleta_sin_resumen() -> None:
    row = AblationRow(
        nivel="B",
        fila="B2",
        etiqueta="Híbrido RRF",
        nota="pendiente",
        status="incompleta",
        report=None,
    )
    assert row.report is None
    assert row.status == "incompleta"


@pytest.mark.parametrize(
    ("status", "con_report"),
    [("final", False), ("incompleta", True)],
)
def test_ablation_row_status_coherente_con_report(status: str, con_report: bool) -> None:
    """``status == "final"`` ⇔ ``report is not None``."""
    report = _summary_from(make_eval_report()) if con_report else None
    with pytest.raises(ValidationError, match="status"):
        AblationRow(
            nivel="A", fila="A1", etiqueta="Dense solo", nota=None, status=status, report=report
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"nivel": "C"},
        {"fila": ""},
        {"etiqueta": "  "},
        {"status": "pendiente"},
        {"extra": 1},
    ],
)
def test_ablation_row_rechaza_campos_invalidos(overrides: dict[str, object]) -> None:
    data: dict[str, object] = {
        "nivel": "A",
        "fila": "A1",
        "etiqueta": "Dense solo",
        "nota": None,
        "status": "incompleta",
        "report": None,
    }
    data.update(overrides)
    with pytest.raises(ValidationError):
        AblationRow.model_validate(data)


def test_ablation_row_es_inmutable() -> None:
    row = AblationRow(
        nivel="A", fila="A1", etiqueta="Dense solo", nota=None, status="incompleta", report=None
    )
    with pytest.raises(ValidationError):
        row.status = "final"  # type: ignore[misc]
