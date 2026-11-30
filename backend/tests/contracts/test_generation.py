"""Tests unitarios para ``finrag.contracts.generation``."""

from __future__ import annotations

import math
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    Citation,
    Claim,
    FinRAGResponse,
    LLMStructuredAnswer,
    VerificationResult,
    render_answer,
    strict_json_schema,
)

from .factories import make_chunk, make_response, make_retrieved, make_trace


def _collect_object_schemas(node: Any) -> list[dict[str, Any]]:
    """Recopila todos los nodos ``type=object`` del esquema JSON (raíz y ``$defs``)."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object":
            found.append(node)
        for val in node.values():
            found.extend(_collect_object_schemas(val))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_object_schemas(item))
    return found


def _assert_no_refs_or_defs(node: Any) -> None:
    """Comprueba recursivamente que el esquema no contiene ``$ref`` ni ``$defs``."""
    if isinstance(node, dict):
        assert "$ref" not in node
        assert "$defs" not in node
        for val in node.values():
            _assert_no_refs_or_defs(val)
    elif isinstance(node, list):
        for item in node:
            _assert_no_refs_or_defs(item)


def test_llm_structured_answer_requires_claims_when_answered_and_empty_when_abstained() -> None:
    """Exige afirmaciones en ``answered``, las prohíbe en ``abstained`` y valida ``answer``."""
    with pytest.raises(ValidationError):
        LLMStructuredAnswer(status=AnswerStatus.ANSWERED, answer="Texto sin citas.", claims=[])

    # Regresión: abstained con claims no vacíos debe fallar.
    with pytest.raises(ValidationError):
        LLMStructuredAnswer(
            status=AnswerStatus.ABSTAINED,
            answer=ABSTENTION_MESSAGE,
            claims=[Claim(text="Afirmación indebida.", citation_ids=["C1"])],
        )

    # Regresión: answer en blanco o vacío debe fallar.
    for blank in ("", "   "):
        with pytest.raises(ValidationError) as exc_info:
            LLMStructuredAnswer(status=AnswerStatus.ABSTAINED, answer=blank, claims=[])
        assert exc_info.value.errors()[0]["loc"] == ("answer",)

    abstained = LLMStructuredAnswer(
        status=AnswerStatus.ABSTAINED,
        answer=ABSTENTION_MESSAGE,
        claims=[],
    )
    assert abstained.status is AnswerStatus.ABSTAINED


def test_claim_rejects_empty_citation_ids_and_blank_text() -> None:
    """Rechaza afirmaciones sin citas o con texto en blanco."""
    with pytest.raises(ValidationError) as cids_exc:
        Claim(text="Afirmación sin respaldo.", citation_ids=[])
    assert cids_exc.value.errors()[0]["loc"] == ("citation_ids",)

    with pytest.raises(ValidationError) as text_exc:
        Claim(text="   ", citation_ids=["C1"])
    assert text_exc.value.errors()[0]["loc"] == ("text",)


def test_render_answer_is_deterministic() -> None:
    """Comprueba el renderizado determinista de ``answer`` a partir de ``claims``."""
    claims = [
        Claim(text="Primera afirmación.", citation_ids=["C1"]),
        Claim(text="Segunda afirmación.", citation_ids=["C1", "C2"]),
    ]
    assert render_answer(claims) == ("Primera afirmación. [C1]\nSegunda afirmación. [C1][C2]")
    assert render_answer([]) == ""


def test_llm_structured_answer_json_round_trip_and_strict_schema() -> None:
    """Verifica round-trip JSON, ``claims`` obligatorio y ``strict_json_schema`` aplanado."""
    model = LLMStructuredAnswer(
        status=AnswerStatus.ANSWERED,
        answer="DORA exige notificar los incidentes graves relacionados con las TIC [C1].",
        claims=[
            Claim(
                text="DORA exige notificar los incidentes graves relacionados con las TIC.",
                citation_ids=["C1"],
            )
        ],
    )
    restored = LLMStructuredAnswer.model_validate_json(model.model_dump_json())
    assert restored == model

    raw_schema = LLMStructuredAnswer.model_json_schema()
    assert "claims" in raw_schema["required"]

    flat_schema = strict_json_schema(LLMStructuredAnswer)
    _assert_no_refs_or_defs(flat_schema)
    object_schemas = _collect_object_schemas(flat_schema)
    assert object_schemas
    for obj_schema in object_schemas:
        assert obj_schema.get("additionalProperties") is False
        assert set(obj_schema.get("required", [])) == set(obj_schema.get("properties", {}).keys())
    assert set(flat_schema["required"]) == {"status", "answer", "claims"}


def test_strict_json_schema_handles_dicts_and_rejects_cycles() -> None:
    """Comprueba diccionarios sin ``properties`` y rechazo de ciclos en ``strict_json_schema``."""

    class _WithDict(BaseModel):
        metadata: dict[str, str]

    dict_schema = strict_json_schema(_WithDict)
    _assert_no_refs_or_defs(dict_schema)
    assert dict_schema["properties"]["metadata"]["required"] == []
    assert dict_schema["properties"]["metadata"]["additionalProperties"] == {"type": "string"}

    class _Recursive(BaseModel):
        child: _Recursive | None = None

    with pytest.raises(ValueError):
        strict_json_schema(_Recursive)


def test_verification_result_consistency() -> None:
    """Comprueba que ``passed`` sea coherente con las listas de errores."""
    ok = VerificationResult(passed=True)
    assert ok.passed is True

    failed = VerificationResult(passed=False, unknown_citation_ids=["C9"])
    assert failed.passed is False

    with pytest.raises(ValidationError):
        VerificationResult(passed=True, unknown_citation_ids=["C9"])

    with pytest.raises(ValidationError):
        VerificationResult(passed=True, unsupported_claims=[0])

    with pytest.raises(ValidationError):
        VerificationResult(passed=False)


def test_finrag_response_answered_invariants() -> None:
    """Valida todas las invariantes de una respuesta en estado ``answered``."""
    valid = make_response()
    assert valid.status is AnswerStatus.ANSWERED

    with pytest.raises(ValidationError):
        make_response(abstention_reason=AbstentionReason.LLM_DECLINED)

    with pytest.raises(ValidationError):
        make_response(claims=[])

    # Afirmación que cita un id no resuelto en ``citations``.
    with pytest.raises(ValidationError):
        make_response(
            claims=[Claim(text="Afirmación no resuelta.", citation_ids=["C2"])],
        )

    # Cita resuelta ausente de ``retrieval_trace.final``.
    c1 = make_retrieved(citation_id="C1")
    trace = make_trace(final=[c1])
    with pytest.raises(ValidationError):
        make_response(
            retrieval_trace=trace,
            claims=[Claim(text="Cita fuera del trace.", citation_ids=["C2"])],
            citations=[
                Citation(
                    citation_id="C2",
                    chunk_id=c1.chunk.chunk_id,
                    label=c1.chunk.citation_label,
                    text=c1.chunk.text,
                    url_oficial=c1.chunk.url_oficial,
                )
            ],
        )

    with pytest.raises(ValidationError):
        make_response(verification=None)

    with pytest.raises(ValidationError):
        make_response(verification=VerificationResult(passed=False, unsupported_claims=[0]))

    failed_gate_trace = make_trace(
        final=[make_retrieved(rerank_score=0.2)],
        tau=0.5,
        max_rerank_score=0.2,
        gate_passed=False,
    )
    with pytest.raises(ValidationError):
        make_response(retrieval_trace=failed_gate_trace)

    # Regresión: answer manipulado con [C99] inventado no coincide con render_answer(claims).
    with pytest.raises(ValidationError):
        make_response(answer="Las entidades notificarán incidentes [C99].")

    # Regresión: query de respuesta distinta a retrieval_trace.query.
    with pytest.raises(ValidationError):
        make_response(query="Otra pregunta distinta.")

    # Regresión: llm_provider o llm_model nulos en answered.
    with pytest.raises(ValidationError):
        make_response(llm_provider=None)
    with pytest.raises(ValidationError):
        make_response(llm_model=None)

    # Regresión: Citation con chunk_id, text, label o url_oficial manipulados respecto al fragmento.
    chunk_c1 = c1.chunk
    with pytest.raises(ValidationError):
        make_response(
            retrieval_trace=trace,
            citations=[
                Citation(
                    citation_id="C1",
                    chunk_id="32022R2554:art-99:0",
                    label=chunk_c1.citation_label,
                    text=chunk_c1.text,
                    url_oficial=chunk_c1.url_oficial,
                )
            ],
        )
    with pytest.raises(ValidationError):
        make_response(
            retrieval_trace=trace,
            citations=[
                Citation(
                    citation_id="C1",
                    chunk_id=chunk_c1.chunk_id,
                    label=chunk_c1.citation_label,
                    text="Texto alterado que no figura en el chunk.",
                    url_oficial=chunk_c1.url_oficial,
                )
            ],
        )
    with pytest.raises(ValidationError):
        make_response(
            retrieval_trace=trace,
            citations=[
                Citation(
                    citation_id="C1",
                    chunk_id=chunk_c1.chunk_id,
                    label="DORA · Art. 99",
                    text=chunk_c1.text,
                    url_oficial=chunk_c1.url_oficial,
                )
            ],
        )

    # Citas duplicadas por citation_id en citations.
    c2 = make_retrieved(
        citation_id="C2",
        final_rank=2,
        chunk=make_chunk(unit_id="art-20", articulo="20"),
    )
    trace_two = make_trace(final=[c1, c2])
    dup_cit = Citation(
        citation_id="C1",
        chunk_id=chunk_c1.chunk_id,
        label=chunk_c1.citation_label,
        text=chunk_c1.text,
        url_oficial=chunk_c1.url_oficial,
    )
    with pytest.raises(ValidationError):
        make_response(retrieval_trace=trace_two, citations=[dup_cit, dup_cit])


def test_finrag_response_abstained_invariants() -> None:
    """Valida todas las invariantes de una respuesta en estado ``abstained``."""
    layer1 = make_response(
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
    )
    assert layer1.verification is None
    assert layer1.llm_provider is None
    assert layer1.llm_model is None
    assert layer1.answer == ABSTENTION_MESSAGE

    with pytest.raises(ValidationError):
        make_response(status=AnswerStatus.ABSTAINED, abstention_reason=None)

    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LLM_DECLINED,
            claims=[Claim(text="No debería estar.", citation_ids=["C1"])],
        )

    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LLM_DECLINED,
            answer="Texto libre no permitido en abstención.",
        )

    # También debe rechazar abstenciones con citas presentes aunque no haya afirmaciones.
    base = make_response()
    base_data = base.model_dump()
    with pytest.raises(ValidationError):
        FinRAGResponse(
            **{
                **base_data,
                "status": AnswerStatus.ABSTAINED,
                "answer": ABSTENTION_MESSAGE,
                "abstention_reason": AbstentionReason.LLM_DECLINED,
                "claims": [],
                "verification": None,
            }
        )

    # Regresión Capa 1: no invoca al LLM (gate_passed=False, verification=None, sin proveedor).
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            verification=VerificationResult(passed=True),
        )
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            retrieval_trace=make_trace(),
        )
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            llm_provider="google_ai_studio",
        )
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            llm_model="gemini-3.8-flash",
        )

    # Motivos posteriores al gate requieren gate_passed=True.
    failed_gate_trace = make_trace(
        final=[make_retrieved(rerank_score=0.2)],
        tau=0.5,
        max_rerank_score=0.2,
        gate_passed=False,
    )
    for reason in (
        AbstentionReason.LLM_DECLINED,
        AbstentionReason.PROVIDER_ERROR,
        AbstentionReason.CITATION_VERIFICATION_FAILED,
    ):
        with pytest.raises(ValidationError):
            make_response(
                status=AnswerStatus.ABSTAINED,
                abstention_reason=reason,
                retrieval_trace=failed_gate_trace,
            )

    # LLM_DECLINED y PROVIDER_ERROR exigen verification=None.
    llm_declined = make_response(
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.LLM_DECLINED,
    )
    assert llm_declined.verification is None
    provider_err = make_response(
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.PROVIDER_ERROR,
    )
    assert provider_err.verification is None

    for reason in (AbstentionReason.LLM_DECLINED, AbstentionReason.PROVIDER_ERROR):
        with pytest.raises(ValidationError):
            make_response(
                status=AnswerStatus.ABSTAINED,
                abstention_reason=reason,
                verification=VerificationResult(passed=False, unknown_citation_ids=["C99"]),
            )

    # La capa 2 acepta una verificación fallida y rechaza verificación nula o superada.
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
            verification=None,
        )

    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
            verification=VerificationResult(passed=True),
        )

    layer2 = make_response(
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
        verification=VerificationResult(passed=False, unknown_citation_ids=["C9"]),
    )
    assert layer2.verification is not None and layer2.verification.passed is False


@pytest.mark.parametrize("bad_str", ["", "   "], ids=["vacio", "solo_espacios"])
def test_generation_strings_reject_blank(bad_str: str) -> None:
    """Rechaza cadenas vacías o de solo espacios en ``Citation`` y ``FinRAGResponse``."""
    chunk = make_chunk()
    with pytest.raises(ValidationError):
        Citation(
            citation_id="C1",
            chunk_id=bad_str,
            label=chunk.citation_label,
            text=chunk.text,
            url_oficial=chunk.url_oficial,
        )
    with pytest.raises(ValidationError):
        Citation(
            citation_id="C1",
            chunk_id=chunk.chunk_id,
            label=bad_str,
            text=chunk.text,
            url_oficial=chunk.url_oficial,
        )
    with pytest.raises(ValidationError):
        Citation(
            citation_id="C1",
            chunk_id=chunk.chunk_id,
            label=chunk.citation_label,
            text=bad_str,
            url_oficial=chunk.url_oficial,
        )
    with pytest.raises(ValidationError):
        make_response(request_id=bad_str)


@pytest.mark.parametrize(
    "bad_float",
    [math.nan, math.inf, -math.inf],
    ids=["nan", "inf_positivo", "inf_negativo"],
)
def test_finrag_response_rejects_nan_and_inf_latency(bad_float: float) -> None:
    """Rechaza ``NaN`` e infinitos en ``FinRAGResponse.latency_ms``."""
    with pytest.raises(ValidationError):
        make_response(latency_ms=bad_float)


def test_finrag_response_json_round_trip() -> None:
    """Verifica el round-trip JSON directo de ``FinRAGResponse``."""
    response = make_response()
    restored = FinRAGResponse.model_validate_json(response.model_dump_json())
    assert restored == response
