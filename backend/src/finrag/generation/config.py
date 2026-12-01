"""Configuración de generación LLM leída desde variables de entorno o ``.env``."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_PROVIDER_ORDER: tuple[str, ...] = ("groq", "gemini", "openrouter")


class SchemaMode(StrEnum):
    """Modo de Structured Outputs por proveedor (D2)."""

    JSON_SCHEMA_STRICT = "json_schema_strict"
    JSON_SCHEMA_STRIPPED = "json_schema_stripped"
    JSON_OBJECT = "json_object"


class GenerationSettings(BaseSettings):
    """Ajustes de proveedores LLM, modelos, timeouts y caché en disco.

    Las claves se almacenan como ``SecretStr`` y las cadenas vacías en claves o
    ``LLM_CACHE_DIR`` se normalizan a ``None`` para que ``.env`` pueda dejarlas
    en blanco.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    groq_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    llm_primary: str = "gemini-3.8-flash"
    groq_model: str = "openai/gpt-oss-20b"
    openrouter_model: str = "baidu/ernie-5.5-flash-preview:free"

    # Groq primero: latencia (~1,2 s) y fiabilidad medidas en el humo real de T3.7; Gemini Flash
    # gratuito devolvía 503/504 (revisión de ADR-001, aprobada por el usuario el 2026-12-01).
    provider_order: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(_DEFAULT_PROVIDER_ORDER)
    )

    gemini_schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRIPPED
    groq_schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRICT
    openrouter_schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRIPPED

    llm_timeout_s: float = Field(default=10.0, gt=0, allow_inf_nan=False)
    llm_max_output_tokens: int = Field(default=2048, ge=1)
    llm_cache_dir: Path | None = None

    openrouter_http_referer: str = "https://github.com/finrag"
    openrouter_app_title: str = "FinRAG"
    openrouter_disable_reasoning: bool = True

    @field_validator("gemini_api_key", "groq_api_key", "openrouter_api_key", mode="before")
    @classmethod
    def _blank_secret_to_none(cls, value: object) -> object:
        """Convierte cadenas vacías o de solo espacios en ``None``."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("llm_cache_dir", mode="before")
    @classmethod
    def _blank_path_to_none(cls, value: object) -> object:
        """Convierte una ruta vacía en ``None`` (caché desactivada por defecto)."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("provider_order", mode="before")
    @classmethod
    def _parse_provider_order(cls, value: object) -> object:
        """Permite configurar ``PROVIDER_ORDER`` como lista o cadena separada por comas."""
        if isinstance(value, str):
            items = [item.strip().lower() for item in value.split(",") if item.strip()]
            return items or list(_DEFAULT_PROVIDER_ORDER)
        return value
