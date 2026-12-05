"""Tests sin red para clasificación de 400 ``json_validate_failed`` y tope 3072 (T4.8b)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest
from pydantic import BaseModel, SecretStr

from finrag.contracts.generation import LLMStructuredAnswer, ProviderOutcome
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.providers import (
    FallbackChain,
    LLMProvider,
    OpenAICompatibleProvider,
    ProviderReply,
)


def _make_api_status_error(status_code: int, code: str, message: str) -> openai.APIStatusError:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(status_code, request=req)
    return openai.APIStatusError(
        message,
        response=resp,
        body={"error": {"code": code, "message": message}},
    )


def _ok_completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        model="openai/gpt-oss-20b",
        usage=None,
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=text),
            )
        ],
    )


class _ScriptedCompletions:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(dict(kwargs))
        item = self._outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FallbackProvider(LLMProvider):
    name = "fallback"
    model = "fallback-model"
    schema_mode = SchemaMode.JSON_SCHEMA_STRIPPED
    has_key = True

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[BaseModel],
        schema_mode: SchemaMode,
    ) -> ProviderReply:
        self.calls += 1
        return ProviderReply(
            text=(
                '{"status": "answered", '
                '"claims": [{"text": "Respaldo ok.", "citation_ids": ["C1"]}]}'
            ),
            latency_ms=10.0,
            http_status=200,
            served_model=self.model,
        )


def test_ca1_400_json_validate_failed_reintenta_con_correccion_y_pasa() -> None:
    """CA1/CA3: 400 ``json_validate_failed`` se clasifica como ``INVALID_JSON`` y reintenta."""
    err = _make_api_status_error(400, "json_validate_failed", "Failed to validate JSON")
    ok = _ok_completion(
        '{"status": "answered", "claims": [{"text": "Corregido.", "citation_ids": ["C1"]}]}'
    )
    scripted = _ScriptedCompletions([err, ok])
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=scripted))

    provider = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("test-key"),
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
    )
    provider._client = fake_client  # type: ignore[assignment]
    chain = FallbackChain([provider])
    res = chain.complete([{"role": "user", "content": "¿Qué exige DORA?"}], LLMStructuredAnswer)

    assert res.parsed is not None
    assert [a.outcome for a in res.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]
    assert len(scripted.calls) == 2
    assert "json_validate_failed" in scripted.calls[1]["messages"][-1]["content"]


def test_ca3_400_json_validate_failed_dos_veces_pasa_al_siguiente_proveedor() -> None:
    """CA3: dos 400 ``json_validate_failed`` seguidos pasan al siguiente proveedor."""
    err1 = _make_api_status_error(400, "json_validate_failed", "Failed to validate JSON 1")
    err2 = _make_api_status_error(400, "json_validate_failed", "Failed to validate JSON 2")
    scripted = _ScriptedCompletions([err1, err2])
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=scripted))

    primary = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("test-key"),
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
    )
    primary._client = fake_client  # type: ignore[assignment]
    fb = _FallbackProvider()
    chain = FallbackChain([primary, fb])
    res = chain.complete([{"role": "user", "content": "¿Qué exige DORA?"}], LLMStructuredAnswer)

    assert res.parsed is not None
    assert res.provider == "fallback"
    assert fb.calls == 1
    assert [a.outcome for a in res.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]


def test_ca3_400_de_otro_tipo_no_reintenta() -> None:
    """CA3 (negativo): un 400 distinto de ``json_validate_failed`` no se reintenta."""
    err = _make_api_status_error(400, "invalid_request_error", "Invalid argument")
    scripted = _ScriptedCompletions([err])
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=scripted))

    primary = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("test-key"),
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
    )
    primary._client = fake_client  # type: ignore[assignment]
    fb = _FallbackProvider()
    chain = FallbackChain([primary, fb])
    res = chain.complete([{"role": "user", "content": "¿Qué exige DORA?"}], LLMStructuredAnswer)

    assert len(scripted.calls) == 1
    assert res.provider == "fallback"
    assert [a.outcome for a in res.attempts] == [
        ProviderOutcome.NON_RETRYABLE_ERROR,
        ProviderOutcome.OK,
    ]


def test_ca4_llm_max_output_tokens_default_3072_y_cache_key_independiente(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CA4: ``llm_max_output_tokens`` por defecto es 3072 y no altera ``LLMCache.make_key``."""
    monkeypatch.delenv("LLM_MAX_OUTPUT_TOKENS", raising=False)
    settings = GenerationSettings(_env_file=None)
    assert settings.llm_max_output_tokens == 3072

    cache = LLMCache(tmp_path)
    msgs = [{"role": "user", "content": "¿Qué exige DORA?"}]
    k1 = cache.make_key(
        provider="groq",
        model="openai/gpt-oss-20b",
        prompt_version="v1",
        messages=msgs,
        schema_name="LLMStructuredAnswer",
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
    )
    k2 = cache.make_key(
        provider="groq",
        model="openai/gpt-oss-20b",
        prompt_version="v1",
        messages=msgs,
        schema_name="LLMStructuredAnswer",
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
    )
    assert k1 == k2
