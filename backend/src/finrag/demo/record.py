"""Grabación determinista de la demo estática (T6.1).

Ejecuta el motor real sobre una lista fija de prompts y serializa las respuestas y el
resumen de ablation para que la demo estática del frontend los consuma sin backend.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from finrag.api.deps import QueryEngine
from finrag.contracts.api import QueryRequest
from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import AbstentionReason, FinRAGResponse
from finrag.generation.config import GenerationSettings
from finrag.retrieval.config import RetrievalSettings

PromptId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
GitSha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,40}$")]


class DemoPrompt(BaseModel):
    """Prompt fijo de la demo estática."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: PromptId
    label: Annotated[str, StringConstraints(min_length=1)]
    query: Annotated[str, StringConstraints(min_length=1)]
    marker: Literal["caso trampa", "adversarial"] | None = None


class DemoConfig(BaseModel):
    """Configuración no secreta con la que se grabó la demo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reranker_model: str
    reranker_backend: str
    tau: float
    provider_order: list[str] = Field(min_length=1)


class DemoRecording(BaseModel):
    """Grabación completa: respuestas del motor indexadas por ``id`` de prompt."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    generated_at: AwareDatetime
    git_sha: GitSha
    config: DemoConfig
    responses: dict[str, FinRAGResponse]


class DemoRecordingError(RuntimeError):
    """Error al grabar la demo (p. ej. fallo del proveedor LLM en un prompt)."""


def load_prompts(path: Path) -> list[DemoPrompt]:
    """Lee ``prompts.json``; ``ValueError`` si la lista está vacía o hay ``id`` duplicados."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    prompts = TypeAdapter(list[DemoPrompt]).validate_python(raw)
    if not prompts:
        raise ValueError(f"La lista de prompts está vacía: {path}")
    ids = [prompt.id for prompt in prompts]
    duplicated = sorted({pid for pid in ids if ids.count(pid) > 1})
    if duplicated:
        raise ValueError(f"Ids de prompt duplicados: {', '.join(duplicated)}")
    return prompts


def build_demo_config(
    retrieval: RetrievalSettings, generation: GenerationSettings, tau: float
) -> DemoConfig:
    """Construye la configuración de la demo con campos no secretos únicamente."""
    return DemoConfig(
        reranker_model=retrieval.reranker_model,
        reranker_backend=retrieval.reranker_backend,
        tau=tau,
        provider_order=list(generation.provider_order),
    )


def record_demo(
    engine: QueryEngine,
    prompts: Sequence[DemoPrompt],
    *,
    config: DemoConfig,
    git_sha: str,
    now: Callable[[], datetime],
) -> DemoRecording:
    """Consulta el motor por cada prompt, en orden, y graba las respuestas."""
    responses: dict[str, FinRAGResponse] = {}
    for prompt in prompts:
        response = engine.answer(QueryRequest(query=prompt.query))
        if response.abstention_reason == AbstentionReason.PROVIDER_ERROR:
            raise DemoRecordingError(
                f"Fallo de proveedor LLM al grabar el prompt '{prompt.id}'; no se publica la demo"
            )
        responses[prompt.id] = response
    return DemoRecording(
        generated_at=now(),
        git_sha=git_sha,
        config=config,
        responses=responses,
    )


def write_demo(recording: DemoRecording, rows: Sequence[AblationRow], out_dir: Path) -> None:
    """Escribe ``responses.json`` y ``eval_summary.json`` de forma atómica por fichero."""
    if not out_dir.is_dir():
        raise FileNotFoundError(f"No existe el directorio de salida: {out_dir}")
    responses_text = _dump_json(recording.model_dump(mode="json"))
    summary_text = _dump_json(TypeAdapter(list[AblationRow]).dump_python(rows, mode="json"))
    targets = [
        (out_dir / "responses.json", responses_text),
        (out_dir / "eval_summary.json", summary_text),
    ]
    staged: list[tuple[Path, Path]] = []
    try:
        for final_path, text in targets:
            staged.append((_stage(out_dir, final_path.name, text), final_path))
    except BaseException:
        for tmp_path, _ in staged:
            tmp_path.unlink(missing_ok=True)
        raise
    for tmp_path, final_path in staged:
        os.replace(tmp_path, final_path)


def _dump_json(data: object) -> str:
    """Serializa a JSON legible en UTF-8 sin escapar acentos, con salto de línea final."""
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _stage(out_dir: Path, name: str, text: str) -> Path:
    """Escribe ``text`` en un temporal del mismo directorio y devuelve su ruta."""
    fd, tmp_name = tempfile.mkstemp(dir=out_dir, prefix=f".{name}.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return Path(tmp_name)
