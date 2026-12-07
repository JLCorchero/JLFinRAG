"""Tests de la grabación determinista de la demo estática (T6.1, Entrega 1).

El motor es un doble controlado que devuelve respuestas reales de las fixtures del frontend.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from finrag.contracts.api import QueryRequest
from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import AbstentionReason, FinRAGResponse
from finrag.demo.record import (
    DemoConfig,
    DemoPrompt,
    DemoRecording,
    DemoRecordingError,
    build_demo_config,
    load_prompts,
    record_demo,
    write_demo,
)
from finrag.generation.config import GenerationSettings
from finrag.retrieval.config import RetrievalSettings

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "frontend" / "src" / "fixtures"
PROMPTS_PATH = REPO_ROOT / "frontend" / "src" / "demo" / "prompts.json"

EXPECTED_IDS = [
    "dora-tlpt",
    "mica-reserva",
    "ia-practicas-prohibidas",
    "mica-dora-entidades-credito",
    "trampa-sepblac",
    "prompt-injection",
]
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
GIT_SHA = "abcdef1"


def _load_response(name: str) -> FinRAGResponse:
    data: Any = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return FinRAGResponse.model_validate(data)


def _load_rows() -> list[AblationRow]:
    data: Any = json.loads((FIXTURES_DIR / "eval_summary.json").read_text(encoding="utf-8"))
    return TypeAdapter(list[AblationRow]).validate_python(data)


def _prompt(pid: str, query: str | None = None) -> DemoPrompt:
    return DemoPrompt(id=pid, label=f"Etiqueta {pid}", query=query or f"Pregunta de {pid}?")


class FakeEngine:
    """Motor doble que registra las peticiones y devuelve respuestas predefinidas en orden."""

    def __init__(self, responses: list[FinRAGResponse]) -> None:
        self._responses = list(responses)
        self.requests: list[QueryRequest] = []

    def answer(self, request: QueryRequest) -> FinRAGResponse:
        self.requests.append(request)
        return self._responses[len(self.requests) - 1]


def _config() -> DemoConfig:
    return DemoConfig(
        reranker_model="BAAI/bge-reranker-v2-m3",
        reranker_backend="onnx-int8",
        tau=0.5,
        provider_order=["groq", "gemini"],
    )


# --- Criterio 1: carga y validación de prompts ---------------------------------------------


def test_load_prompts_real_file_returns_six_prompts_in_order() -> None:
    prompts = load_prompts(PROMPTS_PATH)

    assert [p.id for p in prompts] == EXPECTED_IDS


def test_load_prompts_marks_trap_and_adversarial_prompts() -> None:
    prompts = {p.id: p for p in load_prompts(PROMPTS_PATH)}

    assert prompts["trampa-sepblac"].marker == "caso trampa"
    assert prompts["prompt-injection"].marker == "adversarial"
    assert prompts["dora-tlpt"].marker is None


def test_load_prompts_rejects_duplicated_id(tmp_path: Path) -> None:
    path = tmp_path / "prompts.json"
    raw = [
        {"id": "dup", "label": "A", "query": "uno"},
        {"id": "dup", "label": "B", "query": "dos"},
    ]
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError):
        load_prompts(path)


def test_load_prompts_rejects_empty_list(tmp_path: Path) -> None:
    path = tmp_path / "prompts.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError):
        load_prompts(path)


@pytest.mark.parametrize("bad_id", ["Dora-TLPT", "dora tlpt", " dora", "dora-", "dora--tlpt"])
def test_demo_prompt_rejects_ids_outside_pattern(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        DemoPrompt(id=bad_id, label="x", query="y")


def test_demo_prompt_accepts_slug_id_and_rejects_unknown_marker() -> None:
    assert DemoPrompt(id="dora-tlpt-2", label="x", query="y").id == "dora-tlpt-2"
    with pytest.raises(ValidationError):
        DemoPrompt(id="dora", label="x", query="y", marker="otro")  # type: ignore[arg-type]


# --- Criterio 2: record_demo llama al motor en orden --------------------------------------


def test_record_demo_calls_engine_once_per_prompt_in_order() -> None:
    prompts = [_prompt(pid) for pid in ["uno", "dos", "tres"]]
    engine = FakeEngine([_load_response("answered")] * 3)

    record_demo(engine, prompts, config=_config(), git_sha=GIT_SHA, now=lambda: NOW)

    assert engine.requests == [QueryRequest(query=p.query) for p in prompts]


def test_record_demo_keys_responses_by_prompt_id_and_uses_injected_clock() -> None:
    prompts = [_prompt(pid) for pid in ["uno", "dos"]]
    answered = _load_response("answered")
    engine = FakeEngine([answered, answered])

    recording = record_demo(engine, prompts, config=_config(), git_sha=GIT_SHA, now=lambda: NOW)

    assert set(recording.responses) == {"uno", "dos"}
    assert recording.responses["uno"] == answered
    assert recording.generated_at == NOW
    assert recording.git_sha == GIT_SHA
    assert recording.config == _config()


# --- Criterio 3: provider_error aborta y el resto de abstenciones se graban ---------------


def test_record_demo_raises_with_id_when_last_prompt_hits_provider_error() -> None:
    prompts = [_prompt("uno"), _prompt("dos"), _prompt("ultimo-prompt")]
    engine = FakeEngine(
        [
            _load_response("answered"),
            _load_response("answered"),
            _load_response("abstained_provider_error"),
        ]
    )

    with pytest.raises(DemoRecordingError, match="ultimo-prompt"):
        record_demo(engine, prompts, config=_config(), git_sha=GIT_SHA, now=lambda: NOW)


@pytest.mark.parametrize(
    "reason",
    [
        AbstentionReason.LOW_RETRIEVAL_SCORE,
        AbstentionReason.LLM_DECLINED,
        AbstentionReason.CITATION_VERIFICATION_FAILED,
    ],
)
def test_record_demo_records_non_provider_abstentions(reason: AbstentionReason) -> None:
    fixture_response = _load_response(f"abstained_{reason.value}")
    engine = FakeEngine([fixture_response])

    recording = record_demo(
        engine, [_prompt("uno")], config=_config(), git_sha=GIT_SHA, now=lambda: NOW
    )

    assert recording.responses["uno"].abstention_reason == reason


# --- Criterio 4: escritura atómica de ficheros --------------------------------------------


def _recording() -> DemoRecording:
    engine = FakeEngine([_load_response("answered"), _load_response("abstained_llm_declined")])
    return record_demo(
        engine,
        [_prompt("dora-tlpt"), _prompt("trampa-sepblac")],
        config=_config(),
        git_sha=GIT_SHA,
        now=lambda: NOW,
    )


def test_write_demo_writes_both_files_valid_and_newline_terminated(tmp_path: Path) -> None:
    rows = _load_rows()

    write_demo(_recording(), rows, tmp_path)

    responses_text = (tmp_path / "responses.json").read_text(encoding="utf-8")
    summary_text = (tmp_path / "eval_summary.json").read_text(encoding="utf-8")
    assert responses_text.endswith("\n")
    assert summary_text.endswith("\n")
    assert DemoRecording.model_validate_json(responses_text).git_sha == GIT_SHA
    assert TypeAdapter(list[AblationRow]).validate_json(summary_text) == rows


def test_write_demo_keeps_accents_unescaped(tmp_path: Path) -> None:
    write_demo(_recording(), _load_rows(), tmp_path)

    responses_text = (tmp_path / "responses.json").read_text(encoding="utf-8")
    assert re.search(r"[áéíóúñ¿]", responses_text)
    assert "\\u00" not in responses_text


def test_write_demo_fails_without_partial_output_when_out_dir_missing(tmp_path: Path) -> None:
    missing = tmp_path / "no-existe"

    with pytest.raises(OSError):
        write_demo(_recording(), _load_rows(), missing)

    assert not missing.exists()
    assert list(tmp_path.iterdir()) == []


def test_write_demo_leaves_no_temporary_files(tmp_path: Path) -> None:
    write_demo(_recording(), _load_rows(), tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["eval_summary.json", "responses.json"]


# --- Criterio 5: ausencia de secretos en la salida ----------------------------------------

_SECRET_PATTERN = re.compile(r"gsk_|AIza[0-9A-Za-z_-]{20}|sk-or-|sk-ant-")
_FAKE_SECRETS = {
    "GROQ_API_KEY": "gsk_FAKEFAKEFAKEFAKE0000",
    "GOOGLE_API_KEY": "AIza" + "F" * 35,
    "OPENROUTER_API_KEY": "sk-or-FAKE0000000000000000",
    "QDRANT_API_KEY": "qdrant-FAKE-key-0000",
}


def test_demo_output_contains_no_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name, value in _FAKE_SECRETS.items():
        monkeypatch.setenv(name, value)
    retrieval = RetrievalSettings(_env_file=None)  # type: ignore[call-arg]
    generation = GenerationSettings(_env_file=None)  # type: ignore[call-arg]
    config = build_demo_config(retrieval, generation, tau=0.5)
    engine = FakeEngine([_load_response("answered")])
    recording = record_demo(
        engine, [_prompt("uno")], config=config, git_sha=GIT_SHA, now=lambda: NOW
    )

    write_demo(recording, _load_rows(), tmp_path)

    for filename in ("responses.json", "eval_summary.json"):
        text = (tmp_path / filename).read_text(encoding="utf-8")
        for value in _FAKE_SECRETS.values():
            assert value not in text
        assert _SECRET_PATTERN.search(text) is None


def test_build_demo_config_exposes_only_non_secret_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _FAKE_SECRETS.items():
        monkeypatch.setenv(name, value)
    retrieval = RetrievalSettings(_env_file=None)  # type: ignore[call-arg]
    generation = GenerationSettings(_env_file=None)  # type: ignore[call-arg]

    config = build_demo_config(retrieval, generation, tau=0.42)

    assert config.reranker_model == retrieval.reranker_model
    assert config.reranker_backend == retrieval.reranker_backend
    assert config.tau == 0.42
    assert config.provider_order == list(generation.provider_order)
    dumped = config.model_dump_json()
    for value in _FAKE_SECRETS.values():
        assert value not in dumped


# --- Criterio 6: validación de git_sha ----------------------------------------------------


@pytest.mark.parametrize("bad_sha", ["HEAD", "abc", "a" * 41, "ABCDEF1", "abcdefg"])
def test_recording_rejects_invalid_git_sha(bad_sha: str) -> None:
    with pytest.raises(ValidationError):
        DemoRecording(
            generated_at=NOW,
            git_sha=bad_sha,
            config=_config(),
            responses={},
        )


@pytest.mark.parametrize("good_sha", ["abcdef1", "a" * 40])
def test_recording_accepts_boundary_git_sha_lengths(good_sha: str) -> None:
    recording = DemoRecording(
        generated_at=NOW,
        git_sha=good_sha,
        config=_config(),
        responses={},
    )

    assert recording.git_sha == good_sha
