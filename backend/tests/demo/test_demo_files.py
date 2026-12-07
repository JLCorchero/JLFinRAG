"""Contrato de los ficheros publicados de la demo estática (T6.1, criterio 7).

Estos tests siguen en rojo hasta que ``make demo-record`` (Opus 5.5, motor real) genera los
ficheros en ``frontend/src/demo/``. Es el comportamiento esperado de la Entrega 1.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import AbstentionReason
from finrag.demo.record import DemoPrompt, DemoRecording

DEMO_DIR = Path(__file__).resolve().parents[3] / "frontend" / "src" / "demo"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_published_demo_files_exist() -> None:
    assert (DEMO_DIR / "prompts.json").is_file()
    assert (DEMO_DIR / "responses.json").is_file(), "Falta responses.json (lo genera Opus 5.5)"
    assert (DEMO_DIR / "eval_summary.json").is_file(), "Falta eval_summary.json"


def test_published_responses_validate_and_match_prompt_ids() -> None:
    prompts = TypeAdapter(list[DemoPrompt]).validate_python(_read_json(DEMO_DIR / "prompts.json"))
    recording = DemoRecording.model_validate(_read_json(DEMO_DIR / "responses.json"))

    assert set(recording.responses) == {p.id for p in prompts}


def test_published_responses_contain_no_provider_error() -> None:
    recording = DemoRecording.model_validate(_read_json(DEMO_DIR / "responses.json"))

    for prompt_id, response in recording.responses.items():
        assert response.abstention_reason != AbstentionReason.PROVIDER_ERROR, prompt_id


def test_published_eval_summary_has_no_incomplete_rows() -> None:
    rows = TypeAdapter(list[AblationRow]).validate_python(
        _read_json(DEMO_DIR / "eval_summary.json")
    )

    assert rows
    assert [row.fila for row in rows if row.status == "incompleta"] == []
