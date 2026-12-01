"""Tests unitarios de la CLI ``finrag.generation`` (sin red ni modelos)."""

from __future__ import annotations

import pytest

from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    Citation,
    Claim,
    FinRAGResponse,
    GenerationTrace,
    ProviderAttempt,
    ProviderOutcome,
    VerificationResult,
    render_answer,
)
from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, StageLatencies
from finrag.generation import __main__ as cli
from tests.contracts.factories import make_retrieved, make_trace


def test_cli_parse_defaults_and_flags() -> None:
    """Parsea correctamente flags obligatorios, filtros repetibles y opciones."""
    parser = cli.build_parser()

    args_ok = parser.parse_args(["ask", "¿Qué exige DORA?", "--tau", "0.1"])
    cli._validate_ask_args(parser, args_ok)
    assert args_ok.query == "¿Qué exige DORA?"
    assert args_ok.tau == 0.1
    assert args_ok.mode == RetrievalMode.HYBRID_RERANK.value
    assert args_ok.norma is None
    assert args_ok.json is False
    assert args_ok.no_cache is False

    args_full = parser.parse_args(
        [
            "ask",
            "Consulta",
            "--tau",
            "0.25",
            "--mode",
            "hybrid_rerank",
            "--norma",
            "DORA",
            "--norma",
            "MICA",
            "--articulo",
            "19",
            "--json",
            "--no-cache",
        ]
    )
    cli._validate_ask_args(parser, args_full)
    assert args_full.norma == ["DORA", "MICA"]
    assert args_full.articulo == "19"
    assert args_full.json is True
    assert args_full.no_cache is True

    args_dense = parser.parse_args(["ask", "Consulta", "--mode", "dense"])
    cli._validate_ask_args(parser, args_dense)
    assert args_dense.tau is None


def test_cli_requires_tau_in_hybrid_rerank_and_validates_range(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Exige ``--tau`` en ``hybrid_rerank`` (D5) y rechaza valores fuera de ``[0, 1]``."""
    with pytest.raises(SystemExit) as exc_missing:
        cli.main(["ask", "¿Qué exige DORA?"])
    assert exc_missing.value.code == 2
    assert "--tau" in capsys.readouterr().err

    with pytest.raises(SystemExit) as exc_range:
        cli.main(["ask", "¿Qué exige DORA?", "--tau", "1.5"])
    assert exc_range.value.code == 2
    assert "[0, 1]" in capsys.readouterr().err


def test_cli_format_response_answered_and_abstained() -> None:
    """Comprueba la composición de salida humana para respuesta contestada y abstención."""
    c1 = make_retrieved(citation_id="C1", final_rank=1, rerank_score=0.91)
    trace_ok = make_trace(
        final=[c1],
        tau=0.1,
        latencies=StageLatencies(embed_ms=12.3, search_ms=4.5, rerank_ms=88.9),
    )
    claims = [Claim(text="Las entidades notificarán incidentes graves.", citation_ids=["C1"])]
    citation = Citation(
        citation_id="C1",
        chunk_id=c1.chunk.chunk_id,
        label=c1.chunk.citation_label,
        text=c1.chunk.text,
        url_oficial=c1.chunk.url_oficial,
    )
    answered = FinRAGResponse(
        request_id="req-cli-1",
        query=trace_ok.query,
        status=AnswerStatus.ANSWERED,
        answer=render_answer(claims),
        claims=claims,
        citations=[citation],
        abstention_reason=None,
        retrieval_trace=trace_ok,
        verification=VerificationResult(passed=True),
        generation=GenerationTrace(
            llm_ms=210.4,
            verify_ms=1.2,
            attempts=[
                ProviderAttempt(
                    provider="gemini",
                    model="gemini-3.8-flash",
                    outcome=ProviderOutcome.OK,
                    latency_ms=209.0,
                    http_status=200,
                )
            ],
            prompt_version="v1",
        ),
        llm_provider="gemini",
        llm_model="gemini-3.8-flash",
        latency_ms=317.3,
    )

    text_ok = cli.format_response(answered, tau=0.1)
    assert "NO calibrado" in text_ok
    assert "Estado: answered" in text_ok
    assert "gemini / gemini-3.8-flash" in text_ok
    assert citation.label in text_ok
    assert str(citation.url_oficial) in text_ok
    assert "gemini/gemini-3.8-flash -> ok (209.0 ms http=200)" in text_ok
    assert "embed=12.3 ms" in text_ok
    assert "search=4.5 ms" in text_ok
    assert "rerank=88.9 ms" in text_ok
    assert "llm=210.4 ms" in text_ok
    assert "verify=1.2 ms" in text_ok
    assert "total=317.3 ms" in text_ok

    trace_low = make_trace(
        final=[make_retrieved(citation_id="C1", final_rank=1, rerank_score=0.2)],
        tau=0.8,
        max_rerank_score=0.2,
        gate_passed=False,
        latencies=StageLatencies(embed_ms=10.0, search_ms=3.0, rerank_ms=50.0),
    )
    abstained = FinRAGResponse(
        request_id="req-cli-2",
        query=trace_low.query,
        status=AnswerStatus.ABSTAINED,
        answer=ABSTENTION_MESSAGE,
        claims=[],
        citations=[],
        abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
        retrieval_trace=trace_low,
        verification=None,
        generation=None,
        llm_provider=None,
        llm_model=None,
        latency_ms=63.0,
    )

    text_abs = cli.format_response(abstained, tau=0.8)
    assert "Estado: abstained" in text_abs
    assert "Motivo de abstención: low_retrieval_score" in text_abs
    assert "(ninguna)" in text_abs
    assert "(sin llamadas al LLM)" in text_abs
    assert "llm=- | verify=-" in text_abs


def test_cli_main_json_and_filters_with_fake_engine(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``main --json`` emite un ``FinRAGResponse`` válido y pasa filtros y ``--no-cache``."""
    captured_calls: list[tuple[RetrievalMode, float | None, bool, QueryRequest]] = []

    c1 = make_retrieved(citation_id="C1", final_rank=1, rerank_score=0.9)
    trace = make_trace(query="¿Qué exige DORA?", final=[c1], tau=0.1)
    claims = [Claim(text="Las entidades cumplen DORA.", citation_ids=["C1"])]
    fake_response = FinRAGResponse(
        request_id="req-json-1",
        query="¿Qué exige DORA?",
        status=AnswerStatus.ANSWERED,
        answer=render_answer(claims),
        claims=claims,
        citations=[
            Citation(
                citation_id="C1",
                chunk_id=c1.chunk.chunk_id,
                label=c1.chunk.citation_label,
                text=c1.chunk.text,
                url_oficial=c1.chunk.url_oficial,
            )
        ],
        abstention_reason=None,
        retrieval_trace=trace,
        verification=VerificationResult(passed=True),
        generation=GenerationTrace(
            llm_ms=120.0,
            verify_ms=0.8,
            attempts=[],
            prompt_version="v1",
        ),
        llm_provider="groq",
        llm_model="openai/gpt-oss-20b",
        latency_ms=200.0,
    )

    class _FakeEngine:
        def __init__(self, mode: RetrievalMode, tau: float | None, no_cache: bool) -> None:
            self._mode = mode
            self._tau = tau
            self._no_cache = no_cache

        def answer(self, request: QueryRequest) -> FinRAGResponse:
            captured_calls.append((self._mode, self._tau, self._no_cache, request))
            return fake_response

    monkeypatch.setattr(
        cli,
        "build_engine",
        lambda *, mode, tau, no_cache: _FakeEngine(mode, tau, no_cache),
    )

    cli.main(
        [
            "ask",
            "¿Qué exige DORA?",
            "--tau",
            "0.1",
            "--norma",
            "DORA",
            "--json",
            "--no-cache",
        ]
    )

    out = capsys.readouterr()
    assert "NO calibrado" in out.err
    parsed = FinRAGResponse.model_validate_json(out.out)
    assert parsed.request_id == "req-json-1"
    assert len(captured_calls) == 1
    mode_used, tau_used, no_cache_used, req_used = captured_calls[0]
    assert mode_used is RetrievalMode.HYBRID_RERANK
    assert tau_used == 0.1
    assert no_cache_used is True
    assert req_used.filters == QueryFilters(normas=[Norma.DORA])
