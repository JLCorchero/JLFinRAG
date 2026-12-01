"""Tests unitarios para ``finrag.generation.cache`` (T3.4 y D7)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx
import pytest

from finrag.contracts.generation import AnswerStatus, ProviderOutcome
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.providers import (
    FallbackChain,
    OpenAICompatibleProvider,
    build_provider_chain,
)

from .conftest import openai_ok_response


def test_make_key_changes_with_prompt_version_model_and_schema_mode(
    tmp_path: Path,
    sample_messages: list[dict[str, str]],
) -> None:
    """La clave SHA-256 cambia con ``prompt_version``, ``model`` y ``schema_mode``."""
    cache = LLMCache(tmp_path)
    base_kwargs = {
        "provider": "groq",
        "model": "openai/gpt-oss-20b",
        "prompt_version": "v1",
        "messages": sample_messages,
        "schema_name": "LLMStructuredAnswer",
        "schema_mode": SchemaMode.JSON_SCHEMA_STRICT,
    }
    k_base = cache.make_key(**base_kwargs)  # type: ignore[arg-type]
    k_prompt = cache.make_key(**{**base_kwargs, "prompt_version": "v2"})  # type: ignore[arg-type]
    k_model = cache.make_key(**{**base_kwargs, "model": "openai/gpt-oss-120b"})  # type: ignore[arg-type]
    k_mode = cache.make_key(**{**base_kwargs, "schema_mode": SchemaMode.JSON_OBJECT})  # type: ignore[arg-type]
    k_schema = cache.make_key(
        **{
            **base_kwargs,  # type: ignore[arg-type]
            "schema_json": {"type": "object", "properties": {"a": {"type": "string"}}},
        }
    )
    k_schema_v2 = cache.make_key(
        **{
            **base_kwargs,  # type: ignore[arg-type]
            "schema_json": {"type": "object", "properties": {"b": {"type": "string"}}},
        }
    )
    k_extra = cache.make_key(
        **{**base_kwargs, "extra_body": {"reasoning": {"enabled": False}}}  # type: ignore[arg-type]
    )

    assert len({k_base, k_prompt, k_model, k_mode, k_schema, k_schema_v2, k_extra}) == 7
    assert k_base == cache.make_key(**base_kwargs)  # type: ignore[arg-type]


def test_cache_put_get_round_trip_and_corrupt_entry_resistance(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Escritura atómica en disco y tolerancia a entradas corruptas con warning."""
    caplog.set_level(logging.WARNING)
    cache = LLMCache(tmp_path)
    key = "a" * 64

    assert cache.get(key) is None
    cache.put(key, '{"status":"abstained","claims":[]}')
    assert cache.get(key) == '{"status":"abstained","claims":[]}'
    assert not list(tmp_path.glob(".*.tmp"))

    # Corromper el JSON en disco.
    (tmp_path / f"{key}.json").write_text("{corrupto", encoding="utf-8")
    assert cache.get(key) is None
    assert "corrupta" in caplog.text.lower()

    # Formato JSON válido pero sin campo 'text' de tipo str.
    (tmp_path / f"{key}.json").write_text('{"text": 123}', encoding="utf-8")
    assert cache.get(key) is None


def test_build_provider_chain_wires_disk_cache_when_configured(
    tmp_path: Path,
    sample_messages: list[dict[str, str]],
) -> None:
    """``build_provider_chain`` activa ``LLMCache`` si ``llm_cache_dir`` está configurado."""
    settings = GenerationSettings(
        _env_file=None,  # type: ignore[call-arg]
        llm_cache_dir=tmp_path,
    )
    chain = build_provider_chain(settings)
    assert chain._cache is not None
    assert isinstance(chain._cache, LLMCache)

    # Verifica hit en disco con FallbackChain y proveedor HTTP real mockeado.
    calls = 0

    def groq_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return openai_ok_response(json.dumps({"status": "abstained", "claims": []}))

    from pydantic import SecretStr

    provider = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("test-key"),
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
        http_client=httpx.Client(transport=httpx.MockTransport(groq_handler)),
    )
    disk_chain = FallbackChain([provider], cache=LLMCache(tmp_path), prompt_version="v1")

    first = disk_chain.complete(sample_messages)
    assert first.parsed is not None
    assert first.parsed.status is AnswerStatus.ABSTAINED
    assert calls == 1

    second = disk_chain.complete(sample_messages)
    assert second.parsed == first.parsed
    assert calls == 1
    assert [a.outcome for a in second.attempts] == [ProviderOutcome.CACHE_HIT]


def test_cache_persists_served_model_and_falls_back_on_legacy_entries(
    tmp_path: Path,
    sample_messages: list[dict[str, str]],
) -> None:
    """``LLMCache`` persiste ``served_model`` en ``CACHE_HIT`` y tolera entradas antiguas."""
    from pydantic import SecretStr

    cache = LLMCache(tmp_path)
    calls = 0

    def groq_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return openai_ok_response(
            json.dumps({"status": "abstained", "claims": []}),
            model="openai/gpt-oss-20b-202601",
        )

    provider = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("test-key"),
        schema_mode=SchemaMode.JSON_SCHEMA_STRICT,
        http_client=httpx.Client(transport=httpx.MockTransport(groq_handler)),
    )
    chain = FallbackChain([provider], cache=cache, prompt_version="v1")

    first = chain.complete(sample_messages)
    assert first.model == "openai/gpt-oss-20b-202601"
    assert calls == 1

    second = chain.complete(sample_messages)
    assert calls == 1
    assert second.model == "openai/gpt-oss-20b-202601"
    assert second.attempts[0].outcome is ProviderOutcome.CACHE_HIT
    assert second.attempts[0].model == "openai/gpt-oss-20b-202601"

    # Entrada antigua sin campo ``served_model`` -> fallback retrocompatible a ``provider.model``.
    key_files = list(tmp_path.glob("*.json"))
    assert len(key_files) == 1
    legacy_payload = json.loads(key_files[0].read_text(encoding="utf-8"))
    legacy_payload.pop("served_model", None)
    key_files[0].write_text(json.dumps(legacy_payload), encoding="utf-8")

    third = chain.complete(sample_messages)
    assert calls == 1
    assert third.model == "openai/gpt-oss-20b"
    assert third.attempts[0].outcome is ProviderOutcome.CACHE_HIT
    assert third.attempts[0].model == "openai/gpt-oss-20b"
