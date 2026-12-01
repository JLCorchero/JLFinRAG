"""Fixtures comunes para los tests de generación (sin red ni claves reales)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

import httpx
import pytest

from finrag.generation.cache import CacheEntry
from finrag.generation.config import SchemaMode


class FakeMemoryCache:
    """Caché en memoria que implementa ``LLMCacheProtocol`` para los tests de ``FallbackChain``."""

    def __init__(self) -> None:
        self.store: dict[str, CacheEntry] = {}
        self.put_calls: int = 0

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
    ) -> str:
        payload = json.dumps(
            {
                "provider": provider,
                "model": model,
                "prompt_version": prompt_version,
                "messages": [dict(m) for m in messages],
                "schema_name": schema_name,
                "schema_mode": schema_mode.value,
                "schema_json": schema_json,
                "extra_body": extra_body,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, key: str) -> str | None:
        entry = self.store.get(key)
        return entry.text if entry is not None else None

    def get_entry(self, key: str) -> CacheEntry | None:
        return self.store.get(key)

    def put(self, key: str, value: str, *, served_model: str | None = None) -> None:
        self.put_calls += 1
        self.store[key] = CacheEntry(text=value, served_model=served_model)


def gemini_ok_response(
    text: str | None,
    *,
    finish_reason: str = "STOP",
    model_version: str | None = None,
    empty_candidates: bool = False,
    empty_parts: bool = False,
) -> httpx.Response:
    """Construye una respuesta HTTP 200 válida en formato ``google-genai``."""
    if empty_candidates:
        candidates: list[dict[str, Any]] = []
    elif empty_parts or text is None:
        candidates = [{"content": {"role": "model", "parts": []}, "finishReason": finish_reason}]
    else:
        candidates = [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finishReason": finish_reason,
            }
        ]
    payload: dict[str, Any] = {
        "candidates": candidates,
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 12},
    }
    if model_version is not None:
        payload["modelVersion"] = model_version
    return httpx.Response(200, json=payload)


def openai_ok_response(
    content: str | None,
    *,
    finish_reason: str = "stop",
    empty_choices: bool = False,
    model: str = "test-model",
) -> httpx.Response:
    """Construye una respuesta HTTP 200 válida en formato OpenAI Chat Completions."""
    choices: list[dict[str, Any]] = (
        []
        if empty_choices
        else [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ]
    )
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1700000000,
            "model": model,
            "choices": choices,
            "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22},
        },
    )


@pytest.fixture
def sample_messages() -> list[dict[str, str]]:
    """Mensajes mínimos de sistema y usuario para probar proveedores."""
    return [
        {"role": "system", "content": "Responde solo en JSON estricto."},
        {"role": "user", "content": "¿Qué dice DORA [C1]?"},
    ]
