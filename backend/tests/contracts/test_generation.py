"""Tests unitarios para ``finrag.contracts.generation``."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    Citation,
    Claim,
    FinRAGResponse,
    LLMStructuredAnswer,
    VerificationResult,
)

from .factories import make_response, make_retrieved, make_trace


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


def test_llm_structured_answer_requires_claims_when_answered() -> None:
    """Exige al menos una afirmación cuando ``status`` es ``answered``."""
    with pytest.raises(ValidationError):
        LLMStructuredAnswer(status=AnswerStatus.ANSWERED, answer="Texto sin citas.", claims=[])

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


def test_llm_structured_answer_json_round_trip_and_strict_schema() -> None:
    """Verifica ida y vuelta JSON y ``additionalProperties: false`` en el esquema estricto."""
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

    schema = LLMStructuredAnswer.model_json_schema()
    object_schemas = _collect_object_schemas(schema)
    assert object_schemas
    for obj_schema in object_schemas:
        assert obj_schema.get("additionalProperties") is False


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


def test_finrag_response_abstained_invariants() -> None:
    """Valida todas las invariantes de una respuesta en estado ``abstained``."""
    layer1 = make_response(
        status=AnswerStatus.ABSTAINED,
        abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
    )
    assert layer1.verification is None

    with pytest.raises(ValidationError):
        make_response(status=AnswerStatus.ABSTAINED, abstention_reason=None)

    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LLM_DECLINED,
            claims=[Claim(text="No debería estar.", citation_ids=["C1"])],
        )

    # También debe rechazar abstenciones con citas presentes aunque no haya afirmaciones.
    base = make_response()
    with pytest.raises(ValidationError):
        FinRAGResponse(
            **{
                **base.model_dump(),
                "status": AnswerStatus.ABSTAINED,
                "abstention_reason": AbstentionReason.LLM_DECLINED,
                "claims": [],
            }
        )

    # La capa 1 no invoca al LLM y exige verification=None.
    with pytest.raises(ValidationError):
        make_response(
            status=AnswerStatus.ABSTAINED,
            abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
            verification=VerificationResult(passed=True),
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
