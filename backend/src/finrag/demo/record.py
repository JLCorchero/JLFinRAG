"""Grabación determinista de la demo estática (T6.1, Entrega 1: stubs).

Ejecuta el motor real sobre una lista fija de prompts y serializa las respuestas y el
resumen de ablation para que la demo estática del frontend los consuma sin backend.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from finrag.api.deps import QueryEngine
from finrag.contracts.eval import AblationRow
from finrag.contracts.generation import FinRAGResponse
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
    raise NotImplementedError("T6.1 Entrega 2: pendiente de implementación")


def build_demo_config(
    retrieval: RetrievalSettings, generation: GenerationSettings, tau: float
) -> DemoConfig:
    """Construye la configuración de la demo con campos no secretos únicamente."""
    raise NotImplementedError("T6.1 Entrega 2: pendiente de implementación")


def record_demo(
    engine: QueryEngine,
    prompts: Sequence[DemoPrompt],
    *,
    config: DemoConfig,
    git_sha: str,
    now: Callable[[], datetime],
) -> DemoRecording:
    """Consulta el motor por cada prompt, en orden, y graba las respuestas."""
    raise NotImplementedError("T6.1 Entrega 2: pendiente de implementación")


def write_demo(recording: DemoRecording, rows: Sequence[AblationRow], out_dir: Path) -> None:
    """Escribe ``responses.json`` y ``eval_summary.json`` de forma atómica por fichero."""
    raise NotImplementedError("T6.1 Entrega 2: pendiente de implementación")
