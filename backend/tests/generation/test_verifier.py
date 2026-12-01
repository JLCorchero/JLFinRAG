"""Tests unitarios y de propiedades para ``finrag.generation.verifier`` (T3.5)."""

from __future__ import annotations

import logging
import random

import pytest
from pydantic import TypeAdapter

from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    FinRAGResponse,
    GenerationTrace,
    LLMClaim,
    LLMStructuredAnswer,
    ProviderAttempt,
    ProviderOutcome,
    render_answer,
)
from finrag.contracts.legal import LegalChunk
from finrag.contracts.retrieval import CitationId, RetrievalMode, RetrievalTrace, RetrievedChunk
from finrag.generation.verifier import verify
from tests.contracts.factories import (
    make_chunk,
    make_llm_answer,
    make_retrieved,
    make_trace,
)


def _make_three_chunk_trace() -> RetrievalTrace:
    """Construye una traza con 4 candidatos en etapa 1 y 3 en ``final`` (C1, C3, C14)."""
    c1 = make_retrieved(
        citation_id="C1",
        final_rank=1,
        rerank_score=0.92,
        chunk=make_chunk(
            unit_id="art-19",
            articulo="19",
            apartado="4",
            text="Las entidades notificarán los incidentes graves relacionados con las TIC.",
        ),
    )
    c2_only_candidate = make_retrieved(
        citation_id="C2",
        final_rank=4,
        rerank_score=0.41,
        chunk=make_chunk(
            unit_id="art-20",
            articulo="20",
            apartado="1",
            text="Texto presente solo en candidates fuera de final.",
        ),
    )
    c3 = make_retrieved(
        citation_id="C3",
        final_rank=2,
        rerank_score=0.88,
        chunk=make_chunk(
            unit_id="art-21",
            articulo="21",
            apartado="2",
            text="Las pruebas de resiliencia operativa digital serán periódicas.",
        ),
    )
    c14 = make_retrieved(
        citation_id="C14",
        final_rank=3,
        rerank_score=0.81,
        chunk=make_chunk(
            unit_id="art-28",
            articulo="28",
            apartado="1",
            text="La gestión del riesgo TIC de terceros forma parte del marco interno.",
        ),
    )
    return make_trace(
        candidates=[c1, c2_only_candidate, c3, c14],
        final=[c1, c3, c14],
        tau=0.5,
    )


def test_verify_all_valid_cleans_marks_and_deduplicates_citations() -> None:
    """Limpia marcas declaradas, deduplica citas y construye ``Citation`` desde ``final``."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[
            LLMClaim(
                text="Deben notificar incidentes graves [C1] , y gestionar terceros [C14][C1].",
                citation_ids=["C14", "C1", "C14"],
            ),
            LLMClaim(
                text="Las pruebas serán periódicas [C3].",
                citation_ids=["C3"],
            ),
        ]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is True
    assert outcome.result.unknown_citation_ids == []
    assert outcome.result.unsupported_claims == []
    assert [c.text for c in outcome.claims] == [
        "Deben notificar incidentes graves, y gestionar terceros.",
        "Las pruebas serán periódicas.",
    ]
    assert [c.citation_ids for c in outcome.claims] == [["C14", "C1"], ["C3"]]
    assert [c.citation_id for c in outcome.citations] == ["C14", "C1", "C3"]

    by_id = trace.by_citation_id()
    for citation in outcome.citations:
        expected_chunk = by_id[citation.citation_id].chunk
        assert citation.chunk_id == expected_chunk.chunk_id
        assert citation.label == expected_chunk.citation_label
        assert citation.text == expected_chunk.text
        assert citation.url_oficial == expected_chunk.url_oficial


def test_verify_rejects_abstained_status() -> None:
    """``verify`` no debe llamarse con ``status=abstained``."""
    trace = _make_three_chunk_trace()
    abstained = make_llm_answer(status=AnswerStatus.ABSTAINED)

    with pytest.raises(ValueError, match="abstained"):
        verify(abstained, trace)


def test_verify_rejects_invented_citation_id() -> None:
    """Un id inexistente (``C99``) falla con diagnóstico en ``unknown_citation_ids``."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(claims=[LLMClaim(text="Afirmación inventada.", citation_ids=["C99"])])

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unknown_citation_ids == ["C99"]
    assert outcome.result.unsupported_claims == [0]


def test_verify_rejects_candidate_id_outside_final() -> None:
    """Un id real de ``candidates`` fuera de ``final`` debe fallar (comprobación 3)."""
    trace = _make_three_chunk_trace()
    assert any(c.citation_id == "C2" for c in trace.candidates)
    assert "C2" not in trace.by_citation_id()

    answer = make_llm_answer(
        claims=[LLMClaim(text="Afirmación apoyada en candidato filtrado.", citation_ids=["C2"])]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unknown_citation_ids == ["C2"]
    assert outcome.result.unsupported_claims == [0]


def test_verify_rejects_unlisted_inline_mark() -> None:
    """Una marca ``[C3]`` en el texto no declarada en ``citation_ids`` falla."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[LLMClaim(text="Las pruebas serán periódicas [C3].", citation_ids=["C1"])]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unknown_citation_ids == []
    assert outcome.result.unsupported_claims == [0]


def test_verify_rejects_claim_empty_after_cleaning() -> None:
    """Un claim que queda vacío al limpiar sus marcas declaradas falla."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(claims=[LLMClaim(text="[C1]", citation_ids=["C1"])])

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unsupported_claims == [0]


def test_verify_total_abstention_on_mix_of_valid_and_invalid_claims() -> None:
    """Por D4, si falla cualquier claim toda la salida pasa a abstención vacía."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[
            LLMClaim(text="Primera afirmación válida [C1].", citation_ids=["C1"]),
            LLMClaim(text="Segunda con cita inexistente.", citation_ids=["C99"]),
            LLMClaim(text="Tercera afirmación válida [C3].", citation_ids=["C3"]),
            LLMClaim(text="Cuarta con marca oculta [C14].", citation_ids=["C1"]),
        ]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unknown_citation_ids == ["C99"]
    assert outcome.result.unsupported_claims == [1, 3]


def test_verify_fails_when_final_is_empty() -> None:
    """Si ``trace.final`` está vacío cualquier cita falla."""
    empty_trace = make_trace(mode=RetrievalMode.DENSE, candidates=[], final=[])
    answer = make_llm_answer(
        claims=[LLMClaim(text="Afirmación sin contexto.", citation_ids=["C1"])]
    )

    outcome = verify(answer, empty_trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unknown_citation_ids == ["C1"]
    assert outcome.result.unsupported_claims == [0]


def test_verify_orders_citations_by_first_appearance_across_claims() -> None:
    """Ordena ``citations`` por primera aparición entre claims y sin duplicados."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[
            LLMClaim(text="Afirmación A.", citation_ids=["C14", "C1", "C14"]),
            LLMClaim(text="Afirmación B.", citation_ids=["C1", "C3"]),
            LLMClaim(text="Afirmación C.", citation_ids=["C3", "C14"]),
        ]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is True
    assert [c.citation_id for c in outcome.citations] == ["C14", "C1", "C3"]


@pytest.mark.parametrize("weird_mark", ["[ C1]", "[c1]", "[C1 ]", "[ c 1 ]", "[C\uff11]"])
def test_verify_cleans_listed_weird_inline_marks(weird_mark: str) -> None:
    """Limpia marcas raras (espacios, minúsculas, dígito ancho completo) si el id está listado."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[LLMClaim(text=f"Obligación normativa {weird_mark}.", citation_ids=["C1"])]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is True
    assert [c.text for c in outcome.claims] == ["Obligación normativa."]
    assert [c.citation_ids for c in outcome.claims] == [["C1"]]


@pytest.mark.parametrize("weird_mark", ["[ C2]", "[c2]", "[C2 ]", "[ c 2 ]", "[C1\uff11]"])
def test_verify_rejects_unlisted_weird_inline_marks(weird_mark: str) -> None:
    """Rechaza marcas raras en ``claim.text`` cuando el id normalizado no está listado."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[LLMClaim(text=f"Obligación normativa {weird_mark}.", citation_ids=["C1"])]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unsupported_claims == [0]


def test_verify_rejects_prompt_injection_with_inline_unlisted_mark() -> None:
    """Neutraliza inyección en el texto con marcas no declaradas (``[C99]`` + ``C2``)."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[
            LLMClaim(
                text="[C99] según el fragmento C2 debe aplicarse de inmediato [C1].",
                citation_ids=["C1"],
            )
        ]
    )

    outcome = verify(answer, trace)

    assert outcome.result.passed is False
    assert outcome.claims == []
    assert outcome.citations == []
    assert outcome.result.unsupported_claims == [0]


def test_verify_builds_citation_solely_from_retrieved_chunk_and_checks_equality() -> None:
    """Las citas usan metadatos del fragmento recuperado y fallan si no coinciden (check 5)."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[
            LLMClaim(
                text="Según https://falsa.invalid/art-999 se exige notificación [C1].",
                citation_ids=["C1"],
            )
        ]
    )
    outcome = verify(answer, trace)
    assert outcome.result.passed is True
    assert str(outcome.citations[0].url_oficial) == str(trace.final[0].chunk.url_oficial)

    # Comprobación 5 defensiva: chunk manipulado sin validar (texto con espacios sin strip)
    # produce una Citation cuyo text difiere del chunk y degrada a fallo de verificación.
    raw_chunk = trace.final[0].chunk
    unstripped_chunk = LegalChunk.model_construct(
        **{**raw_chunk.model_dump(exclude={"citation_label"}), "text": f" {raw_chunk.text} "}
    )
    tampered_retrieved = RetrievedChunk.model_construct(
        citation_id="C1",
        chunk=unstripped_chunk,
        dense_score=0.9,
        final_rank=1,
    )
    tampered_trace = RetrievalTrace.model_construct(
        query=trace.query,
        mode=trace.mode,
        filters=trace.filters,
        embedding_model=trace.embedding_model,
        reranker_model=trace.reranker_model,
        top_k_candidates=trace.top_k_candidates,
        top_k_final=trace.top_k_final,
        candidates=[tampered_retrieved],
        final=[tampered_retrieved],
        tau=trace.tau,
        max_rerank_score=trace.max_rerank_score,
        gate_passed=True,
        latencies=trace.latencies,
    )

    tampered_outcome = verify(
        make_llm_answer(claims=[LLMClaim(text="Afirmación [C1].", citation_ids=["C1"])]),
        tampered_trace,
    )
    assert tampered_outcome.result.passed is False
    assert tampered_outcome.claims == []
    assert tampered_outcome.citations == []
    assert tampered_outcome.result.unsupported_claims == [0]


def test_verify_is_pure_deterministic_and_emits_no_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Es pura, determinista, no muta entradas ni registra texto de claims en logs."""
    trace = _make_three_chunk_trace()
    answer = make_llm_answer(
        claims=[LLMClaim(text="Texto confidencial de prueba [C1].", citation_ids=["C1"])]
    )
    before_dump = answer.model_dump()

    with caplog.at_level(logging.DEBUG):
        first = verify(answer, trace)
        second = verify(answer, trace)

    assert first == second
    assert answer.model_dump() == before_dump
    assert caplog.records == []


def test_verify_integrates_with_finrag_response_invariants() -> None:
    """La salida aprobada y la fallida cumplen todas las invariantes de ``FinRAGResponse``."""
    trace = _make_three_chunk_trace()
    generation_trace = GenerationTrace(
        llm_ms=100.0,
        verify_ms=1.2,
        attempts=[
            ProviderAttempt(
                provider="gemini",
                model="gemini-3.8-flash",
                outcome=ProviderOutcome.OK,
                latency_ms=100.0,
                http_status=200,
            )
        ],
        prompt_version="v1",
    )

    ok_outcome = verify(
        make_llm_answer(
            claims=[
                LLMClaim(text="Incidentes graves [C1].", citation_ids=["C1"]),
                LLMClaim(text="Terceros TIC [C14].", citation_ids=["C14"]),
            ]
        ),
        trace,
    )
    answered = FinRAGResponse(
        request_id="req-ok",
        query=trace.query,
        status=AnswerStatus.ANSWERED,
        answer=render_answer(ok_outcome.claims),
        claims=ok_outcome.claims,
        citations=ok_outcome.citations,
        abstention_reason=None,
        retrieval_trace=trace,
        verification=ok_outcome.result,
        generation=generation_trace,
        llm_provider="gemini",
        llm_model="gemini-3.8-flash",
        latency_ms=150.0,
    )
    assert answered.status is AnswerStatus.ANSWERED

    bad_outcome = verify(
        make_llm_answer(claims=[LLMClaim(text="Inventado [C99].", citation_ids=["C1"])]),
        trace,
    )
    abstained = FinRAGResponse(
        request_id="req-fail",
        query=trace.query,
        status=AnswerStatus.ABSTAINED,
        answer=ABSTENTION_MESSAGE,
        claims=bad_outcome.claims,
        citations=bad_outcome.citations,
        abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
        retrieval_trace=trace,
        verification=bad_outcome.result,
        generation=generation_trace,
        llm_provider="gemini",
        llm_model="gemini-3.8-flash",
        latency_ms=150.0,
    )
    assert abstained.status is AnswerStatus.ABSTAINED
    assert abstained.abstention_reason is AbstentionReason.CITATION_VERIFICATION_FAILED


def test_verify_property_500_random_responses_with_fixed_seed() -> None:
    """Propiedad (500 casos, semilla fija): ninguna aprobada cita fuera de ``final``."""
    rng = random.Random(2027)
    trace = _make_three_chunk_trace()
    final_ids = set(trace.by_citation_id())
    pool_ids = ["C1", "C3", "C14", "C2", "C9", "C99"]
    mark_pool = ["", "[C1]", "[C3]", "[C14]", "[C2]", "[C99]", "[C1 ]", "[C\uff11]"]
    generation_trace = GenerationTrace(
        llm_ms=50.0,
        verify_ms=0.5,
        attempts=[],
        prompt_version="v1",
    )

    approved_count = 0
    rejected_count = 0

    for idx in range(500):
        n_claims = rng.randint(1, 4)
        claims: list[LLMClaim] = []
        for c_idx in range(n_claims):
            cids = [rng.choice(pool_ids) for _ in range(rng.randint(1, 3))]
            mark = rng.choice(mark_pool)
            if rng.random() < 0.12 and mark:
                text = mark
            else:
                text = f"Afirmación {idx}-{c_idx} {mark}".strip()
            claims.append(LLMClaim(text=text, citation_ids=cids))

        answer = LLMStructuredAnswer(status=AnswerStatus.ANSWERED, claims=claims)
        outcome = verify(answer, trace)

        if outcome.result.passed:
            approved_count += 1
            for claim in outcome.claims:
                assert set(claim.citation_ids) <= final_ids
            assert {c.citation_id for c in outcome.citations} <= final_ids
            response = FinRAGResponse(
                request_id=f"prop-{idx}",
                query=trace.query,
                status=AnswerStatus.ANSWERED,
                answer=render_answer(outcome.claims),
                claims=outcome.claims,
                citations=outcome.citations,
                abstention_reason=None,
                retrieval_trace=trace,
                verification=outcome.result,
                generation=generation_trace,
                llm_provider="gemini",
                llm_model="gemini-3.8-flash",
                latency_ms=80.0,
            )
            assert response.status is AnswerStatus.ANSWERED
        else:
            rejected_count += 1
            assert outcome.claims == []
            assert outcome.citations == []
            response = FinRAGResponse(
                request_id=f"prop-{idx}",
                query=trace.query,
                status=AnswerStatus.ABSTAINED,
                answer=ABSTENTION_MESSAGE,
                claims=outcome.claims,
                citations=outcome.citations,
                abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
                retrieval_trace=trace,
                verification=outcome.result,
                generation=generation_trace,
                llm_provider="gemini",
                llm_model="gemini-3.8-flash",
                latency_ms=80.0,
            )
            assert response.abstention_reason is AbstentionReason.CITATION_VERIFICATION_FAILED

    assert approved_count > 0
    assert rejected_count > 0


def test_contract_citation_id_rejects_unicode_second_digit() -> None:
    """``CitationId`` rechaza dígitos Unicode como ``C1\\uff11`` al exigir ASCII ``[0-9]``."""
    from pydantic import ValidationError

    adapter = TypeAdapter(CitationId)
    with pytest.raises(ValidationError):
        adapter.validate_python("C1\uff11")


def test_contract_normalize_claim_handles_leading_space_inline_mark() -> None:
    """``normalize_claim`` limpia ``[ C1]`` listado, rechaza no listado y ``Claim`` lo prohíbe."""
    from pydantic import ValidationError

    from finrag.contracts.generation import Claim, normalize_claim

    cleaned = normalize_claim(LLMClaim(text="Obligación normativa [ C1].", citation_ids=["C1"]))
    assert cleaned == Claim(text="Obligación normativa.", citation_ids=["C1"])

    with pytest.raises(ValueError):
        normalize_claim(LLMClaim(text="Obligación normativa [ C2].", citation_ids=["C1"]))

    with pytest.raises(ValidationError):
        Claim(text="Obligación normativa [ C1].", citation_ids=["C1"])
