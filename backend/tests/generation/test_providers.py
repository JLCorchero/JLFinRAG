"""Tests unitarios para proveedores LLM y ``FallbackChain`` (con ``httpx.MockTransport``)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from finrag.contracts.generation import AnswerStatus, LLMStructuredAnswer, ProviderOutcome
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.errors import ProviderError
from finrag.generation.providers import (
    GROQ_BASE_URL,
    OPENROUTER_BASE_URL,
    FallbackChain,
    GeminiProvider,
    OpenAICompatibleProvider,
    build_provider_chain,
)

from .conftest import FakeMemoryCache, gemini_ok_response, openai_ok_response

VALID_ANSWER_JSON = json.dumps(
    {
        "status": "answered",
        "claims": [
            {"text": "DORA exige notificar incidentes graves [C1].", "citation_ids": ["C1"]}
        ],
    }
)
VALID_ABSTAINED_JSON = json.dumps({"status": "abstained", "claims": []})


def _make_gemini(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    api_key: str | None = "secret-gemini-key-xyz",
    schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRIPPED,
) -> GeminiProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider(
        model="gemini-3.8-flash",
        api_key=SecretStr(api_key) if api_key is not None else None,
        timeout_s=5.0,
        max_output_tokens=256,
        schema_mode=schema_mode,
        http_client=client,
    )


def _make_openai_compat(
    name: str,
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    api_key: str | None = "secret-openai-key-xyz",
    schema_mode: SchemaMode = SchemaMode.JSON_SCHEMA_STRICT,
    base_url: str = GROQ_BASE_URL,
    default_headers: dict[str, str] | None = None,
    extra_body: dict[str, Any] | None = None,
) -> OpenAICompatibleProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatibleProvider(
        name=name,
        model="openai/gpt-oss-20b" if name == "groq" else "openrouter/free",
        base_url=base_url,
        api_key=SecretStr(api_key) if api_key is not None else None,
        timeout_s=5.0,
        max_output_tokens=256,
        schema_mode=schema_mode,
        default_headers=default_headers,
        extra_body=extra_body,
        http_client=client,
    )


def test_429_triggers_single_http_request_per_provider(
    sample_messages: list[dict[str, str]],
) -> None:
    """Un 429 produce exactamente 1 petición HTTP por proveedor (reintentos SDK desactivados)."""
    gemini_calls = 0
    groq_calls = 0

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls
        gemini_calls += 1
        return httpx.Response(429, json={"error": {"code": 429, "message": "rate limit"}})

    def groq_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal groq_calls
        groq_calls += 1
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    chain = FallbackChain([_make_gemini(gemini_handler), _make_openai_compat("groq", groq_handler)])
    result = chain.complete(sample_messages)

    assert result.parsed is None
    assert gemini_calls == 1
    assert groq_calls == 1
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.RETRYABLE_ERROR,
        ProviderOutcome.RETRYABLE_ERROR,
    ]
    assert [a.http_status for a in result.attempts] == [429, 429]


def test_200_valid_gemini_primary(sample_messages: list[dict[str, str]]) -> None:
    """200 válido en el proveedor primario devuelve ``LLMStructuredAnswer`` y 1 intento OK."""
    gemini = _make_gemini(lambda _req: gemini_ok_response(VALID_ANSWER_JSON))
    groq = _make_openai_compat("groq", lambda _req: pytest.fail("No debería llamar a groq"))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is not None
    assert result.parsed.status is AnswerStatus.ANSWERED
    assert result.provider == "gemini"
    assert result.model == "gemini-3.8-flash"
    assert len(result.attempts) == 1
    assert result.attempts[0].outcome is ProviderOutcome.OK
    assert result.attempts[0].http_status == 200


def test_429_falls_back_to_next_provider(sample_messages: list[dict[str, str]]) -> None:
    """429 en Gemini pasa inmediatamente a Groq sin reintentar Gemini."""
    gemini = _make_gemini(lambda _req: httpx.Response(429, json={"error": {"code": 429}}))
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is not None
    assert result.provider == "groq"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.RETRYABLE_ERROR,
        ProviderOutcome.OK,
    ]


def test_timeout_falls_back_to_next_provider(sample_messages: list[dict[str, str]]) -> None:
    """Un timeout en el primer proveedor pasa al siguiente con outcome TIMEOUT."""

    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=req)

    gemini = _make_gemini(timeout_handler)
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is not None
    assert result.provider == "groq"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.TIMEOUT,
        ProviderOutcome.OK,
    ]


def test_401_non_retryable_falls_back_without_retry(
    sample_messages: list[dict[str, str]],
) -> None:
    """Un 401 no se reintenta y pasa al siguiente proveedor como NON_RETRYABLE_ERROR."""
    gemini_calls = 0

    def gemini_401(_req: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls
        gemini_calls += 1
        return httpx.Response(401, json={"error": {"code": 401, "message": "unauthorized"}})

    gemini = _make_gemini(gemini_401)
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert gemini_calls == 1
    assert result.parsed is not None
    assert result.provider == "groq"
    assert result.attempts[0].outcome is ProviderOutcome.NON_RETRYABLE_ERROR
    assert result.attempts[0].http_status == 401
    assert result.attempts[1].outcome is ProviderOutcome.OK


def test_invalid_json_retries_once_with_correction_and_without_invalid_output(
    sample_messages: list[dict[str, str]],
) -> None:
    """JSON inválido reintenta 1 vez en el mismo proveedor con turno de corrección limpio."""
    bodies: list[dict[str, Any]] = []
    invalid_payload = '{"status": "answered", "claims": [], "secret_inject": "MALICIOUS_ECHO"}'

    def groq_handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        bodies.append(body)
        if len(bodies) == 1:
            return openai_ok_response(invalid_payload)
        return openai_ok_response(VALID_ANSWER_JSON)

    groq = _make_openai_compat("groq", groq_handler)
    result = FallbackChain([groq]).complete(sample_messages)

    assert len(bodies) == 2
    assert result.parsed is not None
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]
    retry_messages = bodies[1]["messages"]
    assert len(retry_messages) == len(sample_messages)
    assert [m["role"] for m in retry_messages] == ["system", "user"]
    assert "¿Qué dice DORA [C1]?" in retry_messages[-1]["content"]
    assert "MALICIOUS_ECHO" not in json.dumps(retry_messages)
    assert "extra_forbidden" in retry_messages[-1]["content"]


def test_invalid_json_twice_falls_back_to_next_provider(
    sample_messages: list[dict[str, str]],
) -> None:
    """Dos JSON inválidos consecutivos pasan al siguiente proveedor."""
    groq_calls = 0

    def groq_bad(_req: httpx.Request) -> httpx.Response:
        nonlocal groq_calls
        groq_calls += 1
        return openai_ok_response("no es json")

    groq = _make_openai_compat("groq", groq_bad)
    openrouter = _make_openai_compat(
        "openrouter",
        lambda _req: openai_ok_response(VALID_ANSWER_JSON),
        base_url=OPENROUTER_BASE_URL,
        schema_mode=SchemaMode.JSON_OBJECT,
    )

    result = FallbackChain([groq, openrouter]).complete(sample_messages)

    assert groq_calls == 2
    assert result.parsed is not None
    assert result.provider == "openrouter"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]


def test_invalid_json_then_429_or_timeout_on_retry_records_both_and_falls_back(
    sample_messages: list[dict[str, str]],
) -> None:
    """JSON inválido seguido de 429/timeout en el reintento registra ambos y pasa al siguiente."""
    calls = 0

    def groq_handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return openai_ok_response("{invalid")
        raise httpx.ReadTimeout("timeout on retry", request=req)

    groq = _make_openai_compat("groq", groq_handler)
    openrouter = _make_openai_compat(
        "openrouter",
        lambda _req: openai_ok_response(VALID_ABSTAINED_JSON),
        base_url=OPENROUTER_BASE_URL,
        schema_mode=SchemaMode.JSON_OBJECT,
    )

    result = FallbackChain([groq, openrouter]).complete(sample_messages)

    assert result.parsed is not None
    assert result.parsed.status is AnswerStatus.ABSTAINED
    assert result.provider == "openrouter"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.TIMEOUT,
        ProviderOutcome.OK,
    ]


def test_all_providers_fail_returns_none(sample_messages: list[dict[str, str]]) -> None:
    """Si todos los proveedores fallan, ``parsed`` es ``None``."""
    gemini = _make_gemini(lambda _req: httpx.Response(503, json={"error": {"code": 503}}))
    groq = _make_openai_compat("groq", lambda _req: httpx.Response(500, json={"error": "boom"}))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is None
    assert result.provider is None
    assert result.model is None
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.RETRYABLE_ERROR,
        ProviderOutcome.RETRYABLE_ERROR,
    ]


def test_provider_without_key_is_skipped_with_warning(
    sample_messages: list[dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Un proveedor sin API key se omite con warning y pasa al siguiente."""
    caplog.set_level(logging.WARNING)
    gemini = _make_gemini(lambda _req: pytest.fail("No debe hacer HTTP sin clave"), api_key=None)
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is not None
    assert result.provider == "groq"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.SKIPPED_NO_KEY,
        ProviderOutcome.OK,
    ]
    assert "gemini" in caplog.text.lower()


def test_all_providers_without_key_returns_none_with_skipped_attempts(
    sample_messages: list[dict[str, str]],
) -> None:
    """Si ningún proveedor tiene clave, ``parsed=None`` y todos quedan como ``skipped_no_key``."""
    settings = GenerationSettings(
        _env_file=None,  # type: ignore[call-arg]
        gemini_api_key=None,
        groq_api_key=None,
        openrouter_api_key=None,
    )
    chain = build_provider_chain(settings)
    result = chain.complete(sample_messages)

    assert result.parsed is None
    assert result.provider is None
    assert result.model is None
    assert len(result.attempts) == 3
    assert all(a.outcome is ProviderOutcome.SKIPPED_NO_KEY for a in result.attempts)


@pytest.mark.parametrize(
    ("mode", "expected_strict"),
    [
        (SchemaMode.JSON_SCHEMA_STRICT, True),
        (SchemaMode.JSON_SCHEMA_STRIPPED, False),
        (SchemaMode.JSON_OBJECT, None),
    ],
)
def test_openai_request_body_temperature_and_response_format_by_mode(
    sample_messages: list[dict[str, str]],
    mode: SchemaMode,
    expected_strict: bool | None,
) -> None:
    """Comprueba ``temperature=0`` y ``response_format`` (con ``strict``) según ``SchemaMode``."""
    captured_body: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(req.content.decode("utf-8")))
        return openai_ok_response(VALID_ANSWER_JSON)

    provider = _make_openai_compat("groq", handler, schema_mode=mode)
    reply = provider.complete(sample_messages, LLMStructuredAnswer, mode)

    assert LLMStructuredAnswer.model_validate_json(reply.text).status is AnswerStatus.ANSWERED
    assert captured_body["temperature"] == 0.0
    rf = captured_body["response_format"]
    if expected_strict is None:
        assert rf == {"type": "json_object"}
    else:
        assert rf["type"] == "json_schema"
        assert rf["json_schema"]["strict"] is expected_strict
        assert "schema" in rf["json_schema"]


@pytest.mark.parametrize(
    "mode",
    [SchemaMode.JSON_SCHEMA_STRICT, SchemaMode.JSON_SCHEMA_STRIPPED, SchemaMode.JSON_OBJECT],
)
def test_gemini_request_body_temperature_and_schema_mode(
    sample_messages: list[dict[str, str]],
    mode: SchemaMode,
) -> None:
    """Comprueba ``temperature=0``, ``responseMimeType`` y ``responseJsonSchema`` en Gemini."""
    captured_body: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(req.content.decode("utf-8")))
        return gemini_ok_response(VALID_ANSWER_JSON)

    provider = _make_gemini(handler, schema_mode=mode)
    provider.complete(sample_messages, LLMStructuredAnswer, mode)

    gen_cfg = captured_body["generationConfig"]
    assert gen_cfg["temperature"] == 0.0
    assert gen_cfg["responseMimeType"] == "application/json"
    if mode is SchemaMode.JSON_OBJECT:
        assert "responseJsonSchema" not in gen_cfg
    else:
        assert "responseJsonSchema" in gen_cfg


@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: openai_ok_response(None, empty_choices=True),
        lambda: openai_ok_response(None, finish_reason="content_filter"),
        lambda: openai_ok_response('{"status": "answered", "claims": []', finish_reason="length"),
    ],
    ids=["empty_choices", "content_none", "finish_reason_length"],
)
def test_openai_edge_responses_treated_as_invalid_json(
    sample_messages: list[dict[str, str]],
    response_factory: Callable[[], httpx.Response],
) -> None:
    """``choices=[]``, ``content=None`` y ``finish_reason='length'`` cuentan como JSON inválido."""
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return response_factory()

    provider = _make_openai_compat("groq", handler)
    result = FallbackChain([provider]).complete(sample_messages)

    assert calls == 2
    assert result.parsed is None
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.INVALID_JSON,
    ]


def test_secrets_never_appear_in_repr_exceptions_logs_url_or_attempts(
    sample_messages: list[dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """La API key nunca aparece en ``repr``, excepciones, ``caplog``, ``ProviderAttempt`` ni URL."""
    caplog.set_level(logging.DEBUG)
    secret_gemini = "AIzaSySecretGeminiKey987654321"
    secret_groq = "gsk_SecretGroqKey987654321"
    captured_urls: list[str] = []
    captured_auth_headers: list[str] = []

    def gemini_handler(req: httpx.Request) -> httpx.Response:
        captured_urls.append(str(req.url))
        return httpx.Response(401, json={"error": {"code": 401, "message": secret_gemini}})

    def groq_handler(req: httpx.Request) -> httpx.Response:
        captured_urls.append(str(req.url))
        captured_auth_headers.append(req.headers.get("authorization", ""))
        return httpx.Response(500, json={"error": {"message": secret_groq}})

    settings = GenerationSettings(
        _env_file=None,  # type: ignore[call-arg]
        gemini_api_key=SecretStr(secret_gemini),
        groq_api_key=SecretStr(secret_groq),
    )
    assert secret_gemini not in repr(settings)
    assert secret_groq not in repr(settings)

    gemini = _make_gemini(gemini_handler, api_key=secret_gemini)
    groq = _make_openai_compat("groq", groq_handler, api_key=secret_groq)
    assert secret_gemini not in repr(gemini)
    assert secret_groq not in repr(groq)

    with pytest.raises(ProviderError) as exc_info:
        groq.complete(sample_messages, LLMStructuredAnswer, SchemaMode.JSON_SCHEMA_STRICT)
    assert secret_groq not in str(exc_info.value)
    assert secret_groq not in repr(exc_info.value)

    result = FallbackChain([gemini, groq]).complete(sample_messages)
    assert result.parsed is None
    assert all(secret_gemini not in u and secret_groq not in u for u in captured_urls)
    assert captured_auth_headers == [f"Bearer {secret_groq}", f"Bearer {secret_groq}"]
    assert secret_gemini not in caplog.text
    assert secret_groq not in caplog.text
    attempts_dump = json.dumps([a.model_dump() for a in result.attempts])
    assert secret_gemini not in attempts_dump
    assert secret_groq not in attempts_dump


def test_cache_hit_skips_http_and_never_caches_errors_or_invalid_json(
    sample_messages: list[dict[str, str]],
) -> None:
    """Caché: acierto → ``cache_hit`` sin HTTP; errores/inválido no se guardan; ``abstained`` sí."""
    cache = FakeMemoryCache()
    calls = 0

    def groq_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return openai_ok_response("{bad json")
        if calls == 2:
            return openai_ok_response(VALID_ABSTAINED_JSON)
        pytest.fail("No debería haber más llamadas HTTP tras cachear")

    groq = _make_openai_compat("groq", groq_handler)
    chain = FallbackChain([groq], cache=cache, prompt_version="v1")

    first = chain.complete(sample_messages)
    assert first.parsed is not None
    assert first.parsed.status is AnswerStatus.ABSTAINED
    assert calls == 2
    assert cache.put_calls == 1
    assert [a.outcome for a in first.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]

    second = chain.complete(sample_messages)
    assert second.parsed == first.parsed
    assert calls == 2
    assert [a.outcome for a in second.attempts] == [ProviderOutcome.CACHE_HIT]

    # Un error de proveedor no escribe en caché.
    err_cache = FakeMemoryCache()
    err_groq = _make_openai_compat("groq", lambda _req: httpx.Response(500, json={"error": "err"}))
    err_res = FallbackChain([err_groq], cache=err_cache).complete(sample_messages)
    assert err_res.parsed is None
    assert err_cache.put_calls == 0


def test_openrouter_default_headers_are_sent(sample_messages: list[dict[str, str]]) -> None:
    """OpenRouter envía las cabeceras genéricas ``HTTP-Referer`` y ``X-Title``."""
    captured_headers: dict[str, str] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured_headers.update({k.lower(): v for k, v in req.headers.items()})
        return openai_ok_response(VALID_ABSTAINED_JSON)

    provider = _make_openai_compat(
        "openrouter",
        handler,
        base_url=OPENROUTER_BASE_URL,
        schema_mode=SchemaMode.JSON_OBJECT,
        default_headers={"HTTP-Referer": "https://github.com/finrag", "X-Title": "FinRAG"},
    )
    provider.complete(sample_messages, LLMStructuredAnswer, SchemaMode.JSON_OBJECT)

    assert captured_headers.get("http-referer") == "https://github.com/finrag"
    assert captured_headers.get("x-title") == "FinRAG"


def test_served_model_propagates_to_chain_result_and_attempt(
    sample_messages: list[dict[str, str]],
) -> None:
    """``served_model`` de Gemini y OpenAI-compatible se propaga a ``ChainResult.model``."""
    gemini = _make_gemini(
        lambda _req: gemini_ok_response(VALID_ANSWER_JSON, model_version="gemini-3.8-flash-001")
    )
    res_gemini = FallbackChain([gemini]).complete(sample_messages)
    assert res_gemini.model == "gemini-3.8-flash-001"
    assert res_gemini.attempts[0].model == "gemini-3.8-flash-001"

    groq = _make_openai_compat(
        "groq",
        lambda _req: openai_ok_response(VALID_ANSWER_JSON, model="openai/gpt-oss-20b-202601"),
    )
    res_groq = FallbackChain([groq]).complete(sample_messages)
    assert res_groq.model == "openai/gpt-oss-20b-202601"
    assert res_groq.attempts[0].model == "openai/gpt-oss-20b-202601"


def test_openrouter_default_model_is_concrete_free_not_router() -> None:
    """Por defecto OpenRouter usa un modelo ``:free`` concreto, no ``openrouter/free``."""
    settings = GenerationSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.openrouter_model == "baidu/ernie-5.5-flash-preview:free"
    assert settings.openrouter_model.endswith(":free")
    assert settings.openrouter_model != "openrouter/free"
    assert settings.openrouter_schema_mode is SchemaMode.JSON_SCHEMA_STRIPPED
    assert settings.llm_max_output_tokens == 3072


def test_openrouter_disables_reasoning_in_extra_body(
    sample_messages: list[dict[str, str]],
) -> None:
    """``build_provider_chain`` configura ``reasoning.enabled=False`` solo para OpenRouter."""
    settings = GenerationSettings(
        _env_file=None,  # type: ignore[call-arg]
        groq_api_key=SecretStr("gsk-test"),
        openrouter_api_key=SecretStr("or-test"),
        provider_order=["groq", "openrouter"],
    )
    chain = build_provider_chain(settings)
    groq_provider, openrouter_provider = chain._providers
    assert isinstance(groq_provider, OpenAICompatibleProvider)
    assert isinstance(openrouter_provider, OpenAICompatibleProvider)
    assert groq_provider._extra_body is None
    assert openrouter_provider._extra_body == {"reasoning": {"enabled": False}}

    captured_bodies: list[dict[str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(req.content.decode("utf-8")))
        return openai_ok_response(VALID_ABSTAINED_JSON)

    openrouter_mock = _make_openai_compat(
        "openrouter",
        handler,
        base_url=OPENROUTER_BASE_URL,
        schema_mode=SchemaMode.JSON_SCHEMA_STRIPPED,
        extra_body={"reasoning": {"enabled": False}},
    )
    openrouter_mock.complete(sample_messages, LLMStructuredAnswer, SchemaMode.JSON_SCHEMA_STRIPPED)
    assert captured_bodies[0].get("reasoning") == {"enabled": False}


def test_openrouter_reasoning_can_be_kept_enabled_via_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``OPENROUTER_DISABLE_REASONING=false`` evita inyectar ``reasoning`` en ``extra_body``."""
    monkeypatch.setenv("OPENROUTER_DISABLE_REASONING", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    settings = GenerationSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.openrouter_disable_reasoning is False

    chain = build_provider_chain(settings)
    openrouter_providers = [p for p in chain._providers if p.name == "openrouter"]
    assert len(openrouter_providers) == 1
    assert isinstance(openrouter_providers[0], OpenAICompatibleProvider)
    assert openrouter_providers[0].extra_body is None


@pytest.mark.parametrize("raw_order", ["", "   "])
def test_empty_provider_order_falls_back_to_default_groq_first(
    monkeypatch: pytest.MonkeyPatch,
    raw_order: str,
) -> None:
    """``PROVIDER_ORDER`` vacío o con espacios revierte al orden por defecto (Groq primero)."""
    monkeypatch.setenv("PROVIDER_ORDER", raw_order)
    settings = GenerationSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.provider_order == ["groq", "gemini", "openrouter"]


def test_provider_constructor_defaults_match_generation_settings() -> None:
    """Los valores por defecto de los proveedores coinciden con ``GenerationSettings``."""
    settings = GenerationSettings(_env_file=None)  # type: ignore[call-arg]
    gemini = GeminiProvider(model="gemini-3.8-flash", api_key=None)
    openai_compat = OpenAICompatibleProvider(
        name="groq",
        model="openai/gpt-oss-20b",
        base_url=GROQ_BASE_URL,
        api_key=None,
    )
    assert gemini._timeout_s == settings.llm_timeout_s == 10.0
    assert gemini._max_output_tokens == settings.llm_max_output_tokens == 3072
    assert openai_compat._timeout_s == settings.llm_timeout_s == 10.0
    assert openai_compat._max_output_tokens == settings.llm_max_output_tokens == 3072


@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: gemini_ok_response(None, empty_candidates=True),
        lambda: gemini_ok_response('{"status": "answered"', finish_reason="MAX_TOKENS"),
        lambda: gemini_ok_response(None, finish_reason="SAFETY", empty_parts=True),
        lambda: gemini_ok_response(None, finish_reason="STOP", empty_parts=True),
    ],
    ids=["empty_candidates", "finish_reason_max_tokens", "finish_reason_safety", "empty_parts"],
)
def test_gemini_edge_responses_treated_as_invalid_json_and_fallback(
    sample_messages: list[dict[str, str]],
    response_factory: Callable[[], httpx.Response],
) -> None:
    """``candidates=[]``, ``MAX_TOKENS``, ``SAFETY`` y sin partes → ``INVALID_JSON`` y fallback."""
    calls = 0

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return response_factory()

    gemini = _make_gemini(gemini_handler)
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))
    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert calls == 2
    assert result.parsed is not None
    assert result.provider == "groq"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]


def test_gemini_response_text_value_error_falls_back_as_invalid_json(
    sample_messages: list[dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si ``response.text`` lanza ``ValueError`` en ``google-genai``, degrada a ``INVALID_JSON``."""

    class _BlockedResponse:
        model_version = "gemini-3.8-flash-001"
        candidates = (type("_Cand", (), {"finish_reason": "STOP"})(),)
        usage_metadata = None

        @property
        def text(self) -> str:
            raise ValueError("Candidate blocked by safety filter")

    gemini = _make_gemini(lambda _req: gemini_ok_response(VALID_ANSWER_JSON))
    assert gemini._client is not None
    monkeypatch.setattr(
        gemini._client.models,
        "generate_content",
        lambda **_kwargs: _BlockedResponse(),
    )
    groq = _make_openai_compat("groq", lambda _req: openai_ok_response(VALID_ANSWER_JSON))

    result = FallbackChain([gemini, groq]).complete(sample_messages)

    assert result.parsed is not None
    assert result.provider == "groq"
    assert [a.outcome for a in result.attempts] == [
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.INVALID_JSON,
        ProviderOutcome.OK,
    ]


def test_correction_turn_preserves_role_alternation_in_multiturn_history() -> None:
    """El reintento D3 no introduce dos mensajes ``user`` seguidos en historiales multi-turno."""
    captured_roles: list[list[str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        captured_roles.append([m["role"] for m in body["messages"]])
        if len(captured_roles) == 1:
            return openai_ok_response("{bad")
        return openai_ok_response(VALID_ANSWER_JSON)

    messages = [
        {"role": "system", "content": "Sistema"},
        {"role": "user", "content": "Turno 1"},
        {"role": "assistant", "content": '{"status":"abstained","claims":[]}'},
        {"role": "user", "content": "Turno 2"},
    ]
    groq = _make_openai_compat("groq", handler)
    result = FallbackChain([groq]).complete(messages)

    assert result.parsed is not None
    assert captured_roles == [
        ["system", "user", "assistant", "user"],
        ["system", "user", "assistant", "user"],
    ]


def test_cache_key_differs_when_extra_body_changes(
    sample_messages: list[dict[str, str]],
) -> None:
    """Cambiar ``extra_body`` invalida la clave de caché en ``FallbackChain``."""
    cache = FakeMemoryCache()
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return openai_ok_response(VALID_ABSTAINED_JSON)

    p_with_extra = _make_openai_compat(
        "openrouter",
        handler,
        base_url=OPENROUTER_BASE_URL,
        extra_body={"reasoning": {"enabled": False}},
    )
    p_without_extra = _make_openai_compat(
        "openrouter",
        handler,
        base_url=OPENROUTER_BASE_URL,
        extra_body=None,
    )

    FallbackChain([p_with_extra], cache=cache).complete(sample_messages)
    FallbackChain([p_without_extra], cache=cache).complete(sample_messages)

    assert calls == 2
    assert cache.put_calls == 2


@pytest.mark.network
@pytest.mark.parametrize("provider_name", ["gemini", "groq", "openrouter"])
def test_network_provider_smoke(provider_name: str) -> None:
    """Llamada real opcional por proveedor; se salta si falta su clave en el entorno."""
    settings = GenerationSettings()
    key_map = {
        "gemini": settings.gemini_api_key,
        "groq": settings.groq_api_key,
        "openrouter": settings.openrouter_api_key,
    }
    if key_map[provider_name] is None:
        pytest.skip(f"Falta la clave de {provider_name} en el entorno/.env")

    single_settings = settings.model_copy(update={"provider_order": [provider_name]})
    chain = build_provider_chain(single_settings)
    messages = [
        {
            "role": "system",
            "content": (
                "Responde únicamente con JSON válido según el esquema. "
                "Si no hay fragmentos, devuelve status='abstained' y claims=[]."
            ),
        },
        {"role": "user", "content": "Sin fragmentos disponibles. Abstente."},
    ]
    result = chain.complete(messages)
    assert result.parsed is not None
    assert result.provider == provider_name
