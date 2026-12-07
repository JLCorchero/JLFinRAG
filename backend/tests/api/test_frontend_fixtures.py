"""Validación contractual de las fixtures estáticas consumidas por el frontend."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import AbstentionReason, FinRAGResponse

FIXTURES_DIR = Path(__file__).resolve().parents[3] / "frontend" / "src" / "fixtures"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_frontend_fixtures_match_public_pydantic_contracts() -> None:
    assert FIXTURES_DIR.is_dir(), f"No existe el directorio de fixtures: {FIXTURES_DIR}"

    answered_path = FIXTURES_DIR / "answered.json"
    assert answered_path.is_file(), f"Falta la fixture: {answered_path.name}"
    FinRAGResponse.model_validate(_read_json(answered_path))

    expected_reasons = {reason.value for reason in AbstentionReason}
    abstention_paths = sorted(FIXTURES_DIR.glob("abstained_*.json"))
    actual_reasons = {path.stem.removeprefix("abstained_") for path in abstention_paths}
    assert actual_reasons == expected_reasons
    for path in abstention_paths:
        response = FinRAGResponse.model_validate(_read_json(path))
        expected_reason = path.stem.removeprefix("abstained_")
        assert response.abstention_reason is not None
        assert response.abstention_reason.value == expected_reason

    summary_path = FIXTURES_DIR / "eval_summary.json"
    assert summary_path.is_file(), f"Falta la fixture: {summary_path.name}"
    rows = TypeAdapter(list[AblationRow]).validate_python(_read_json(summary_path))
    assert any(row.status == "final" and row.report is not None for row in rows)
    assert any(row.status == "incompleta" and row.report is None for row in rows)
