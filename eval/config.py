"""Configuración y resolución de parámetros del runner de evaluación (Fase 4, T4.4)."""

from __future__ import annotations

import json
import math
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from finrag.contracts.eval import EvalSplit
from finrag.contracts.retrieval import RetrievalMode
from finrag.retrieval.config import RetrievalSettings

DEFAULT_DATASET_PATH = Path("eval/datasets/golden_v1.jsonl")
DEFAULT_REPORTS_DIR = Path("eval/reports")
INTERMEDIATE_REPORTS_SUBDIR = "runs"
DEFAULT_TAU_CONFIG_PATH = Path("eval/config/tau.json")
DEFAULT_LLM_CACHE_DIR = Path("data/cache/llm")
DEFAULT_JUDGE_CACHE_DIR = Path("data/cache/ragas_judge")
DEFAULT_EMBED_CACHE_DIR = Path("data/cache/ragas_embeddings")

DEFAULT_GENERATOR_PROVIDER = "groq"
DEFAULT_ANTHROPIC_JUDGE_MODEL = "claude-haiku-5-5"
DEFAULT_GROQ_JUDGE_MODEL = "qwen/qwen3.8-27b"
DEFAULT_PROVISIONAL_TAU = 0.1
DEFAULT_BOOTSTRAP_N = 1000
DEFAULT_BOOTSTRAP_SEED = 42
DEFAULT_JUDGE_TIMEOUT_S = 30.0
DEFAULT_JUDGE_MAX_RETRIES = 3
DEFAULT_JUDGE_MAX_OUTPUT_TOKENS = 8192
DEFAULT_JUDGE_BACKOFF_BASE_S = 2.0
DEFAULT_RAGAS_STRICTNESS = 3


class GateSignal(StrEnum):
    """Señal del gate de capa 1 sobre los fragmentos finales del reranker."""

    MAX = "max"
    MEAN_TOP2 = "mean_top2"


class JudgeProvider(StrEnum):
    """Proveedores admitidos para el juez RAGAS (D5: un único juez por ejecución)."""

    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    GROQ = "groq"
    OPENROUTER = "openrouter"


class EvalJudgeSettings(BaseSettings):
    """Ajustes de los jueces RAGAS leídos desde variables de entorno o ``.env``."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: SecretStr | None = None
    eval_anthropic_judge_model: str = DEFAULT_ANTHROPIC_JUDGE_MODEL
    eval_groq_judge_model: str = DEFAULT_GROQ_JUDGE_MODEL
    judge_max_output_tokens: int = Field(
        default=DEFAULT_JUDGE_MAX_OUTPUT_TOKENS,
        gt=0,
        validation_alias=AliasChoices("EVAL_JUDGE_MAX_OUTPUT_TOKENS", "judge_max_output_tokens"),
    )

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _blank_secret_to_none(cls, value: object) -> object:
        """Convierte cadenas vacías o de solo espacios en ``None``."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("eval_anthropic_judge_model", "eval_groq_judge_model", mode="before")
    @classmethod
    def _blank_model_to_default(cls, value: object, info: ValidationInfo) -> object:
        """Restaura el modelo por defecto si la variable de entorno está vacía."""
        if isinstance(value, str) and value.strip() == "":
            return (
                DEFAULT_ANTHROPIC_JUDGE_MODEL
                if info.field_name == "eval_anthropic_judge_model"
                else DEFAULT_GROQ_JUDGE_MODEL
            )
        return value


class EvalRunConfig(BaseModel):
    """Configuración validada de una ejecución de ``eval.run``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_path: Path = DEFAULT_DATASET_PATH
    split: EvalSplit = EvalSplit.TEST
    mode: RetrievalMode = RetrievalMode.HYBRID_RERANK
    reranker_model: str | None = None
    reranker_backend: Literal["flag", "transformers", "onnx-int8"] | None = None
    top_k_candidates: int | None = Field(default=None, ge=1, le=99)
    collection: str | None = None
    gate_signal: GateSignal = GateSignal.MAX
    tau_file: Path | None = None
    tau: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    retrieval_only: bool = False
    judge_provider: JudgeProvider | None = JudgeProvider.GEMINI
    no_judge: bool = False
    max_llm_calls: int | None = Field(default=None, ge=0)
    out_dir: Path = DEFAULT_REPORTS_DIR
    validate_distribution: bool | None = None
    require_final: bool = True
    judge_max_retries: int = Field(default=DEFAULT_JUDGE_MAX_RETRIES, ge=0)
    judge_backoff_base_s: float = Field(
        default=DEFAULT_JUDGE_BACKOFF_BASE_S, ge=0.0, allow_inf_nan=False
    )
    judge_timeout_s: float = Field(default=DEFAULT_JUDGE_TIMEOUT_S, gt=0.0, allow_inf_nan=False)
    ragas_strictness: int = Field(default=DEFAULT_RAGAS_STRICTNESS, ge=1)
    min_interval_s: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    bootstrap_n: int = Field(default=DEFAULT_BOOTSTRAP_N, ge=1)
    bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED
    llm_cache_dir: Path = DEFAULT_LLM_CACHE_DIR
    judge_cache_dir: Path = DEFAULT_JUDGE_CACHE_DIR
    embed_cache_dir: Path = DEFAULT_EMBED_CACHE_DIR
    generator_provider: str = DEFAULT_GENERATOR_PROVIDER


def sanitize_cache_segment(value: str) -> str:
    """Convierte un nombre de modelo o proveedor en un segmento seguro de ruta."""
    return "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "__" for ch in value)


def _extract_tau_from_rerankers(
    data: dict[str, object],
    *,
    path: Path,
    reranker_model: str | None,
    reranker_backend: str | None,
) -> object:
    """Resuelve ``tau`` en el formato ``{"default": slug, "rerankers": {...}}``."""
    rerankers = data.get("rerankers")
    if not isinstance(rerankers, dict):
        raise ValueError(f"el campo 'rerankers' en {path} debe ser un objeto JSON")

    if reranker_model is None:
        default_slug = data.get("default")
        if not isinstance(default_slug, str) or default_slug not in rerankers:
            raise ValueError(f"no se encontró una entrada 'default' válida en {path}")
        entry = rerankers[default_slug]
        if (
            reranker_backend is not None
            and isinstance(entry, dict)
            and entry.get("reranker_backend") != reranker_backend
        ):
            raise ValueError(
                f"la entrada 'default' ({default_slug}) en {path} no coincide con "
                f"reranker_backend={reranker_backend!r}"
            )
        return entry.get("tau") if isinstance(entry, dict) else entry

    model_matches = [
        entry
        for entry in rerankers.values()
        if isinstance(entry, dict) and entry.get("reranker_model") == reranker_model
    ]
    if reranker_backend is not None:
        matches = [
            entry for entry in model_matches if entry.get("reranker_backend") == reranker_backend
        ]
        if not matches:
            raise ValueError(
                f"no se encontró entrada en {path} para reranker_model={reranker_model!r} "
                f"y reranker_backend={reranker_backend!r}"
            )
        if len(matches) > 1:
            raise ValueError(
                f"múltiples entradas ambiguas en {path} para reranker_model={reranker_model!r} "
                f"y reranker_backend={reranker_backend!r}"
            )
        return matches[0].get("tau")

    if not model_matches:
        raise ValueError(f"no se encontró entrada en {path} para reranker_model={reranker_model!r}")
    if len(model_matches) > 1:
        backends = ", ".join(
            sorted(
                {
                    str(m.get("reranker_backend"))
                    for m in model_matches
                    if m.get("reranker_backend") is not None
                }
            )
        )
        raise ValueError(
            f"modelo ambiguo en {path} para reranker_model={reranker_model!r}: "
            f"especifica reranker_backend (disponibles: {backends})"
        )
    return model_matches[0].get("tau")


def load_tau_from_file(
    path: Path,
    *,
    reranker_model: str | None = None,
    reranker_backend: str | None = None,
) -> float:
    """Lee el umbral ``tau`` desde un fichero JSON de propuesta o configuración."""
    if not path.is_file():
        raise FileNotFoundError(f"no existe el fichero de umbral tau: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"fichero tau JSON inválido ({path}): {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"el fichero tau debe contener un objeto JSON: {path}")

    raw_tau: object = None
    if "rerankers" in data:
        raw_tau = _extract_tau_from_rerankers(
            data,
            path=path,
            reranker_model=reranker_model,
            reranker_backend=reranker_backend,
        )
    else:
        if reranker_model is not None:
            by_reranker = data.get("by_reranker")
            if isinstance(by_reranker, dict) and reranker_model in by_reranker:
                entry = by_reranker[reranker_model]
                raw_tau = entry.get("tau") if isinstance(entry, dict) else entry
            elif reranker_model in data:
                entry = data[reranker_model]
                raw_tau = entry.get("tau") if isinstance(entry, dict) else entry

        if raw_tau is None and "tau" in data:
            raw_tau = data["tau"]

    if not isinstance(raw_tau, (int, float)) or isinstance(raw_tau, bool):
        raise ValueError(f"no se encontró un valor numérico 'tau' válido en {path}")

    tau_val = float(raw_tau)
    if not math.isfinite(tau_val) or not (0.0 <= tau_val <= 1.0):
        raise ValueError(f"el valor 'tau' en {path} debe estar en [0, 1]: {tau_val}")
    return tau_val


def resolve_tau(
    *,
    mode: RetrievalMode,
    explicit_tau: float | None,
    tau_file: Path | None,
    retrieval_settings: RetrievalSettings,
    reranker_model: str | None,
    reranker_backend: str | None = None,
    default_tau_path: Path = DEFAULT_TAU_CONFIG_PATH,
) -> tuple[float | None, str | None]:
    """Resuelve ``tau`` para ``hybrid_rerank`` y devuelve ``(None, None)`` en otros modos."""
    if mode is not RetrievalMode.HYBRID_RERANK:
        return None, None
    if explicit_tau is not None:
        return explicit_tau, "cli"
    if tau_file is not None:
        return (
            load_tau_from_file(
                tau_file, reranker_model=reranker_model, reranker_backend=reranker_backend
            ),
            str(tau_file),
        )
    if retrieval_settings.rerank_tau is not None:
        return retrieval_settings.rerank_tau, "env"
    if default_tau_path.is_file():
        return (
            load_tau_from_file(
                default_tau_path,
                reranker_model=reranker_model,
                reranker_backend=reranker_backend,
            ),
            str(default_tau_path),
        )
    return DEFAULT_PROVISIONAL_TAU, "provisional"


def resolve_judge_provider(
    *,
    requested_judge: JudgeProvider | None,
    generator_provider: str,
    retrieval_only: bool,
    no_judge: bool,
    gemini_available: bool,
    openrouter_available: bool,
    groq_available: bool = False,
    anthropic_available: bool = False,
    allow_switch_on_collision: bool = True,
) -> tuple[JudgeProvider | None, str]:
    """Aplica la regla ``judge_provider != generator_provider`` (ADR-003 / D5)."""
    if retrieval_only:
        return None, "desactivado (--retrieval-only)"
    if no_judge or requested_judge is None:
        return None, "desactivado (--no-judge)"

    gen_norm = generator_provider.strip().casefold()
    if requested_judge is JudgeProvider.GROQ:
        # Mismo proveedor con modelo distinto está permitido; la igualdad de modelo
        # se valida antes de evaluar.
        return JudgeProvider.GROQ, "configurado"

    if requested_judge.value.casefold() != gen_norm:
        return requested_judge, "configurado"

    if allow_switch_on_collision:
        alternative = (
            JudgeProvider.OPENROUTER
            if requested_judge is JudgeProvider.GEMINI
            else JudgeProvider.GEMINI
        )
        alt_available = (
            openrouter_available if alternative is JudgeProvider.OPENROUTER else gemini_available
        )
        if alternative.value.casefold() != gen_norm and alt_available:
            return alternative, (
                f"cambiado de {requested_judge.value} a {alternative.value} "
                "por regla juez != generador"
            )

    return None, (
        f"métricas RAGAS omitidas: el juez '{requested_judge.value}' coincide con el generador"
    )
