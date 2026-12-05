"""Proveedores LLM (``google-genai`` y ``openai``) y cadena de fallback (D1, D2, D3, D7)."""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import httpx
import openai
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, SecretStr, ValidationError

from finrag.contracts.generation import (
    LLMStructuredAnswer,
    ProviderAttempt,
    ProviderOutcome,
    strict_json_schema,
)
from finrag.generation.cache import CacheEntry, LLMCache
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.errors import ErrorKind, ProviderError
from finrag.generation.prompt import PROMPT_VERSION

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


@dataclass(frozen=True, slots=True)
class ProviderReply:
    """Respuesta cruda de un proveedor LLM antes de la validación Pydantic."""

    text: str
    latency_ms: float
    http_status: int | None = None
    usage: dict[str, int] | None = None
    served_model: str | None = None


@runtime_checkable
class LLMCacheProtocol(Protocol):
    """Interfaz mínima de caché en disco usada por ``FallbackChain`` (D7)."""

    def make_key(
        self,
        *,
        provider: str,
        model: str,
        prompt_version: str,
        messages: Sequence[Mapping[str, str]],
        schema_name: str,
        schema_mode: SchemaMode,
        schema_json: Mapping[str, Any] | None = None,
        extra_body: Mapping[str, Any] | None = None,
    ) -> str: ...

    def get(self, key: str) -> str | None: ...

    def get_entry(self, key: str) -> CacheEntry | None: ...

    def put(self, key: str, value: str, *, served_model: str | None = None) -> None: ...


@runtime_checkable
class LLMProvider(Protocol):
    """Contrato común para los proveedores LLM síncronos de FinRAG."""

    name: str
    model: str
    schema_mode: SchemaMode

    @property
    def has_key(self) -> bool: ...

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[BaseModel],
        schema_mode: SchemaMode,
    ) -> ProviderReply: ...


def _map_http_status_to_kind(status_code: int | None) -> ErrorKind:
    """Mapea un código de estado HTTP a ``ErrorKind`` según D3."""
    if status_code == 408:
        return ErrorKind.TIMEOUT
    if status_code == 429 or (status_code is not None and 500 <= status_code < 600):
        return ErrorKind.RETRYABLE
    if status_code is not None and 400 <= status_code < 500:
        return ErrorKind.NON_RETRYABLE
    return ErrorKind.RETRYABLE


def _error_kind_to_outcome(kind: ErrorKind) -> ProviderOutcome:
    """Convierte ``ErrorKind`` en ``ProviderOutcome``."""
    if kind is ErrorKind.TIMEOUT:
        return ProviderOutcome.TIMEOUT
    if kind is ErrorKind.INVALID_JSON:
        return ProviderOutcome.INVALID_JSON
    if kind is ErrorKind.NON_RETRYABLE:
        return ProviderOutcome.NON_RETRYABLE_ERROR
    return ProviderOutcome.RETRYABLE_ERROR


def _extract_error_code(exc: openai.APIStatusError) -> str | None:
    """Extrae ``error.code`` del cuerpo estructurado sin exponer texto libre ni secretos."""
    body = getattr(exc, "body", None)
    if not isinstance(body, Mapping):
        return None
    err = body.get("error")
    if isinstance(err, Mapping) and isinstance(err.get("code"), str):
        return str(err["code"])
    code = body.get("code")
    return str(code) if isinstance(code, str) else None


def _build_correction_turn(exc: ValidationError) -> str:
    """Genera un turno de corrección breve con rutas y tipos de error Pydantic (D3).

    No incluye el texto de la salida inválida para evitar reinyectar contenido no
    verificado en la conversación.
    """
    issues = []
    for err in exc.errors()[:6]:
        loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
        err_type = str(err.get("type", "validation_error"))
        issues.append(f"{loc} ({err_type})")
    summary = "; ".join(issues) if issues else "invalid_json"
    return (
        "Tu respuesta anterior no cumple el esquema JSON requerido "
        f"(errores de validación: {summary}). "
        "Responde únicamente con un objeto JSON válido que respete exactamente el esquema: "
        '{"status": "answered" | "abstained", "claims": [{"text": "...", "citation_ids": ["C1"]}]}.'
    )


def _append_correction_to_last_user(
    messages: Sequence[Mapping[str, str]],
    correction: str,
) -> list[dict[str, str]]:
    """Añade ``correction`` al último turno ``user`` para mantener la alternancia de roles."""
    copied = [{"role": m["role"], "content": m["content"]} for m in messages]
    for idx in range(len(copied) - 1, -1, -1):
        if copied[idx]["role"] == "user":
            copied[idx]["content"] = f"{copied[idx]['content']}\n\n{correction}"
            return copied
    copied.append({"role": "user", "content": correction})
    return copied


def build_response_format(
    schema: type[BaseModel],
    schema_mode: SchemaMode,
) -> dict[str, Any]:
    """Construye ``response_format`` compatible con OpenAI Chat Completions según ``SchemaMode``."""
    if schema_mode is SchemaMode.JSON_SCHEMA_STRICT:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": strict_json_schema(schema, strip_validation_keywords=False),
            },
        }
    if schema_mode is SchemaMode.JSON_SCHEMA_STRIPPED:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": False,
                "schema": strict_json_schema(schema, strip_validation_keywords=True),
            },
        }
    return {"type": "json_object"}


class GeminiProvider:
    """Proveedor nativo de Gemini mediante ``google-genai`` (D1)."""

    def __init__(
        self,
        *,
        model: str,
        api_key: SecretStr | None,
        timeout_s: float = 10.0,
        max_output_tokens: int = 3072,
        schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRIPPED,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.name = "gemini"
        self.model = model
        self.schema_mode = schema_mode
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._max_output_tokens = max_output_tokens
        self._client: genai.Client | None = None
        if api_key is not None:
            self._client = genai.Client(
                api_key=api_key.get_secret_value(),
                http_options=genai_types.HttpOptions(
                    timeout=int(timeout_s * 1000),
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                    httpx_client=http_client,
                ),
            )

    @property
    def has_key(self) -> bool:
        return self._api_key is not None

    def __repr__(self) -> str:
        return (
            f"GeminiProvider(name={self.name!r}, model={self.model!r}, "
            f"schema_mode={self.schema_mode.value!r}, has_key={self.has_key})"
        )

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[BaseModel],
        schema_mode: SchemaMode,
    ) -> ProviderReply:
        if self._client is None:
            raise ProviderError(ErrorKind.NON_RETRYABLE, None, "Gemini API key no configurada")

        system_parts: list[str] = []
        contents: list[genai_types.Content] = []
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            if role == "system":
                system_parts.append(content)
            else:
                genai_role = "model" if role == "assistant" else "user"
                contents.append(
                    genai_types.Content(
                        role=genai_role,
                        parts=[genai_types.Part.from_text(text=content)],
                    )
                )

        config_kwargs: dict[str, Any] = {
            "temperature": 0.0,
            "max_output_tokens": self._max_output_tokens,
            "response_mime_type": "application/json",
        }
        if system_parts:
            config_kwargs["system_instruction"] = "\n\n".join(system_parts)

        if schema_mode is SchemaMode.JSON_SCHEMA_STRICT:
            config_kwargs["response_json_schema"] = strict_json_schema(
                schema, strip_validation_keywords=False
            )
        elif schema_mode is SchemaMode.JSON_SCHEMA_STRIPPED:
            config_kwargs["response_json_schema"] = strict_json_schema(
                schema, strip_validation_keywords=True
            )

        config = genai_types.GenerateContentConfig(**config_kwargs)

        t0 = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
        except genai_errors.APIError as exc:
            kind = _map_http_status_to_kind(exc.code)
            raise ProviderError(kind, exc.code, f"Gemini API error (status={exc.code})") from exc
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, "Gemini request timeout") from exc
        except (httpx.TransportError, OSError) as exc:
            raise ProviderError(ErrorKind.RETRYABLE, None, "Gemini transport error") from exc

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        served_model = getattr(response, "model_version", None) or self.model

        # Respuestas límite (sin candidatos, MAX_TOKENS, SAFETY o sin texto) → JSON inválido.
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return ProviderReply(
                text="", latency_ms=elapsed_ms, http_status=200, served_model=served_model
            )
        finish_reason = getattr(candidates[0], "finish_reason", None)
        finish_reason_str = str(finish_reason) if finish_reason is not None else ""
        if finish_reason_str.endswith(
            ("MAX_TOKENS", "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII")
        ):
            return ProviderReply(
                text="", latency_ms=elapsed_ms, http_status=200, served_model=served_model
            )

        try:
            raw_text = response.text
        except ValueError:
            raw_text = ""
        text = raw_text or ""
        usage: dict[str, int] | None = None
        usage_meta = getattr(response, "usage_metadata", None)
        if usage_meta is not None:
            usage = {}
            if getattr(usage_meta, "prompt_token_count", None) is not None:
                usage["input_tokens"] = int(usage_meta.prompt_token_count)
            if getattr(usage_meta, "candidates_token_count", None) is not None:
                usage["output_tokens"] = int(usage_meta.candidates_token_count)

        return ProviderReply(
            text=text,
            latency_ms=elapsed_ms,
            http_status=200,
            usage=usage,
            served_model=served_model,
        )


class OpenAICompatibleProvider:
    """Proveedor compatible con OpenAI mediante el SDK ``openai`` (Groq y OpenRouter, D1)."""

    def __init__(
        self,
        *,
        name: str,
        model: str,
        base_url: str,
        api_key: SecretStr | None,
        timeout_s: float = 10.0,
        max_output_tokens: int = 3072,
        schema_mode: SchemaMode = SchemaMode.JSON_OBJECT,
        default_headers: Mapping[str, str] | None = None,
        extra_body: Mapping[str, Any] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.schema_mode = schema_mode
        self._base_url = base_url
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._max_output_tokens = max_output_tokens
        self._extra_body = dict(extra_body) if extra_body else None
        self._client: openai.OpenAI | None = None
        if api_key is not None:
            self._client = openai.OpenAI(
                api_key=api_key.get_secret_value(),
                base_url=base_url,
                timeout=timeout_s,
                max_retries=0,
                default_headers=dict(default_headers) if default_headers else None,
                http_client=http_client,
            )

    @property
    def has_key(self) -> bool:
        return self._api_key is not None

    @property
    def extra_body(self) -> dict[str, Any] | None:
        return dict(self._extra_body) if self._extra_body is not None else None

    def __repr__(self) -> str:
        return (
            f"OpenAICompatibleProvider(name={self.name!r}, model={self.model!r}, "
            f"schema_mode={self.schema_mode.value!r}, has_key={self.has_key})"
        )

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[BaseModel],
        schema_mode: SchemaMode,
    ) -> ProviderReply:
        if self._client is None:
            raise ProviderError(
                ErrorKind.NON_RETRYABLE, None, f"{self.name} API key no configurada"
            )

        response_format = build_response_format(schema, schema_mode)
        payload_messages: list[dict[str, str]] = [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]

        t0 = time.perf_counter()
        try:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=payload_messages,  # type: ignore[arg-type]
                temperature=0.0,
                max_tokens=self._max_output_tokens,
                response_format=response_format,  # type: ignore[arg-type]
                extra_body=self._extra_body,
            )
        except openai.APITimeoutError as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, f"{self.name} request timeout") from exc
        except openai.RateLimitError as exc:
            raise ProviderError(ErrorKind.RETRYABLE, 429, f"{self.name} rate limit (429)") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError(ErrorKind.RETRYABLE, None, f"{self.name} connection error") from exc
        except openai.APIStatusError as exc:
            if exc.status_code == 400 and _extract_error_code(exc) == "json_validate_failed":
                raise ProviderError(
                    ErrorKind.INVALID_JSON,
                    400,
                    f"{self.name} json_validate_failed (400)",
                ) from exc
            kind = _map_http_status_to_kind(exc.status_code)
            raise ProviderError(
                kind, exc.status_code, f"{self.name} API error (status={exc.status_code})"
            ) from exc
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise ProviderError(ErrorKind.TIMEOUT, None, f"{self.name} request timeout") from exc
        except (httpx.TransportError, OSError) as exc:
            raise ProviderError(ErrorKind.RETRYABLE, None, f"{self.name} transport error") from exc

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        served_model = getattr(completion, "model", None) or self.model

        if not completion.choices:
            return ProviderReply(
                text="", latency_ms=elapsed_ms, http_status=200, served_model=served_model
            )

        choice = completion.choices[0]
        if choice.finish_reason == "length" or choice.message.content is None:
            return ProviderReply(
                text="", latency_ms=elapsed_ms, http_status=200, served_model=served_model
            )

        usage: dict[str, int] | None = None
        if completion.usage is not None:
            usage = {
                "input_tokens": int(completion.usage.prompt_tokens),
                "output_tokens": int(completion.usage.completion_tokens),
            }

        return ProviderReply(
            text=choice.message.content,
            latency_ms=elapsed_ms,
            http_status=200,
            usage=usage,
            served_model=served_model,
        )


@dataclass(frozen=True, slots=True)
class ChainResult:
    """Resultado consolidado de ``FallbackChain.complete``."""

    parsed: LLMStructuredAnswer | None
    attempts: list[ProviderAttempt]
    provider: str | None
    model: str | None


class FallbackChain:
    """Ejecuta la cadena de proveedores con política D3 y caché por proveedor D7."""

    def __init__(
        self,
        providers: Sequence[LLMProvider],
        *,
        cache: LLMCacheProtocol | None = None,
        prompt_version: str = PROMPT_VERSION,
    ) -> None:
        self._providers = list(providers)
        self._cache = cache
        self._prompt_version = prompt_version

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[LLMStructuredAnswer] = LLMStructuredAnswer,
    ) -> ChainResult:
        """Recorre los proveedores hasta obtener un ``LLMStructuredAnswer`` o agotar cadena."""
        attempts: list[ProviderAttempt] = []
        schema_json = schema.model_json_schema()

        for provider in self._providers:
            if not provider.has_key:
                logger.warning("Proveedor %s omitido: API key no configurada.", provider.name)
                attempts.append(
                    ProviderAttempt(
                        provider=provider.name,
                        model=provider.model,
                        outcome=ProviderOutcome.SKIPPED_NO_KEY,
                        latency_ms=0.0,
                        http_status=None,
                    )
                )
                continue

            cache_key: str | None = None
            if self._cache is not None:
                cache_key = self._cache.make_key(
                    provider=provider.name,
                    model=provider.model,
                    prompt_version=self._prompt_version,
                    messages=messages,
                    schema_name=schema.__name__,
                    schema_mode=provider.schema_mode,
                    schema_json=schema_json,
                    extra_body=getattr(provider, "extra_body", None),
                )
                cached_entry = self._cache.get_entry(cache_key)
                if cached_entry is not None:
                    try:
                        parsed_cached = schema.model_validate_json(cached_entry.text)
                    except ValidationError:
                        logger.warning(
                            "Entrada de caché corrupta para %s/%s; se ignora.",
                            provider.name,
                            provider.model,
                        )
                    else:
                        hit_model = cached_entry.served_model or provider.model
                        attempts.append(
                            ProviderAttempt(
                                provider=provider.name,
                                model=hit_model,
                                outcome=ProviderOutcome.CACHE_HIT,
                                latency_ms=0.0,
                                http_status=None,
                            )
                        )
                        return ChainResult(
                            parsed=parsed_cached,
                            attempts=attempts,
                            provider=provider.name,
                            model=hit_model,
                        )

            current_messages: list[Mapping[str, str]] = list(messages)
            for attempt_idx in range(2):
                t0 = time.perf_counter()
                try:
                    reply = provider.complete(current_messages, schema, provider.schema_mode)
                except ProviderError as exc:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    logger.warning(
                        "Fallo en proveedor %s (%s): %s",
                        provider.name,
                        provider.model,
                        exc.message,
                    )
                    attempts.append(
                        ProviderAttempt(
                            provider=provider.name,
                            model=provider.model,
                            outcome=_error_kind_to_outcome(exc.kind),
                            latency_ms=elapsed_ms,
                            http_status=exc.status,
                        )
                    )
                    if exc.kind is ErrorKind.INVALID_JSON and attempt_idx == 0:
                        current_messages = _append_correction_to_last_user(
                            messages,
                            "json_validate_failed: devuelve únicamente JSON válido "
                            "conforme al esquema.",
                        )
                        continue
                    break

                attempt_model = reply.served_model or provider.model
                try:
                    parsed = schema.model_validate_json(reply.text)
                except ValidationError as exc:
                    attempts.append(
                        ProviderAttempt(
                            provider=provider.name,
                            model=attempt_model,
                            outcome=ProviderOutcome.INVALID_JSON,
                            latency_ms=reply.latency_ms,
                            http_status=reply.http_status,
                        )
                    )
                    if attempt_idx == 0:
                        current_messages = _append_correction_to_last_user(
                            messages, _build_correction_turn(exc)
                        )
                        continue
                    break

                attempts.append(
                    ProviderAttempt(
                        provider=provider.name,
                        model=attempt_model,
                        outcome=ProviderOutcome.OK,
                        latency_ms=reply.latency_ms,
                        http_status=reply.http_status,
                    )
                )
                if self._cache is not None and cache_key is not None:
                    self._cache.put(cache_key, reply.text, served_model=attempt_model)
                return ChainResult(
                    parsed=parsed,
                    attempts=attempts,
                    provider=provider.name,
                    model=attempt_model,
                )

        return ChainResult(parsed=None, attempts=attempts, provider=None, model=None)


def build_provider_chain(
    settings: GenerationSettings,
    *,
    cache: LLMCacheProtocol | None = None,
    prompt_version: str = PROMPT_VERSION,
) -> FallbackChain:
    """Construye ``FallbackChain`` en el orden configurado en ``GenerationSettings``."""
    resolved_cache = cache
    if resolved_cache is None and settings.llm_cache_dir is not None:
        resolved_cache = LLMCache(settings.llm_cache_dir)
    providers: list[LLMProvider] = []
    for name in settings.provider_order:
        if name == "gemini":
            providers.append(
                GeminiProvider(
                    model=settings.llm_primary,
                    api_key=settings.gemini_api_key,
                    timeout_s=settings.llm_timeout_s,
                    max_output_tokens=settings.llm_max_output_tokens,
                    schema_mode=settings.gemini_schema_mode,
                )
            )
        elif name == "groq":
            providers.append(
                OpenAICompatibleProvider(
                    name="groq",
                    model=settings.groq_model,
                    base_url=GROQ_BASE_URL,
                    api_key=settings.groq_api_key,
                    timeout_s=settings.llm_timeout_s,
                    max_output_tokens=settings.llm_max_output_tokens,
                    schema_mode=settings.groq_schema_mode,
                )
            )
        elif name == "openrouter":
            providers.append(
                OpenAICompatibleProvider(
                    name="openrouter",
                    model=settings.openrouter_model,
                    base_url=OPENROUTER_BASE_URL,
                    api_key=settings.openrouter_api_key,
                    timeout_s=settings.llm_timeout_s,
                    max_output_tokens=settings.llm_max_output_tokens,
                    schema_mode=settings.openrouter_schema_mode,
                    default_headers={
                        "HTTP-Referer": settings.openrouter_http_referer,
                        "X-Title": settings.openrouter_app_title,
                    },
                    # Los modelos :free de OpenRouter activan reasoning por defecto y consumen
                    # el presupuesto de salida antes de emitir JSON (T3.7b).
                    extra_body=(
                        {"reasoning": {"enabled": False}}
                        if settings.openrouter_disable_reasoning
                        else None
                    ),
                )
            )
        else:
            logger.warning("Proveedor desconocido en provider_order: %s", name)

    return FallbackChain(providers, cache=resolved_cache, prompt_version=prompt_version)
