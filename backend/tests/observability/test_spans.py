"""Criterios T5.3 CA1-CA9 para la instrumentación del pipeline FinRAG."""

from __future__ import annotations

import pytest
from opentelemetry.trace import StatusCode

from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import AbstentionReason, AnswerStatus
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation import engine as engine_module
from tests.observability.support import (
    FakeChain,
    FakeSearcher,
    make_declined_chain,
    make_engine,
)

_SENTINEL = "CONSULTA-SECRETA-123 ¿art. 19?"
_FAKE_CHUNK_TEXTS = (
    "TEXTO-FALSO-DEL-CHUNK-UNO; contenido regulatorio de prueba.",
    "TEXTO-FALSO-DEL-CHUNK-DOS; otro contenido de prueba.",
)


def _spans(exporter):
    return {span.name: span for span in exporter.get_finished_spans()}


def _assert_private(spans) -> None:
    for span in spans.values():
        for value in span.attributes.values():
            assert _SENTINEL not in str(value)
            assert all(text not in str(value) for text in _FAKE_CHUNK_TEXTS)
        for event in span.events:
            assert all(
                _SENTINEL not in str(value)
                and all(text not in str(value) for text in _FAKE_CHUNK_TEXTS)
                for value in event.attributes.values()
            )


def test_ca1_hybrid_rerank_emite_spans_encadenados_y_resultados(memory_tracing) -> None:
    provider, exporter = memory_tracing
    engine, _, _, _ = make_engine(tracer_provider=provider)

    response = engine.answer(QueryRequest(query="¿Qué exige DORA sobre incidentes?"))
    spans = _spans(exporter)

    assert set(spans) == {
        "finrag.answer",
        "stage.retrieval",
        "stage.rerank",
        "stage.gate",
        "stage.llm",
        "stage.verifier",
    }
    root = spans["finrag.answer"]
    assert root.attributes["finrag.status"] == "answered"
    assert root.attributes["abstention_reason"] == "none"
    assert root.attributes["error_kind"] == "none"
    assert spans["stage.gate"].attributes["gate.passed"] is True
    assert spans["stage.gate"].attributes["gate.tau"] == 0.5
    assert spans["stage.gate"].attributes["gate.max_rerank_score"] == 0.9
    assert spans["stage.llm"].attributes["llm.attempts"] == 1
    assert spans["stage.llm"].attributes["llm.provider"] == "fake-provider"
    assert spans["stage.llm"].attributes["llm.model"] == "fake-model"
    assert spans["stage.verifier"].attributes["verifier.passed"] is True
    for span in spans.values():
        if span.name.startswith("stage."):
            assert span.parent is not None and span.parent.span_id == root.context.span_id
            assert span.context.trace_id == root.context.trace_id
    _assert_private(spans)
    assert response.status is AnswerStatus.ANSWERED


def test_ca2_gate_cortado_omite_llm_y_verificador_y_no_expone_textos(memory_tracing) -> None:
    provider, exporter = memory_tracing
    engine, _, _, chain = make_engine(gate_passed=False, tracer_provider=provider)

    response = engine.answer(QueryRequest(query=_SENTINEL))
    spans = _spans(exporter)

    assert {"stage.retrieval", "stage.rerank", "stage.gate"} <= set(spans)
    assert "stage.llm" not in spans
    assert "stage.verifier" not in spans
    assert spans["stage.gate"].attributes["gate.passed"] is False
    assert spans["finrag.answer"].attributes["abstention_reason"] == "low_retrieval_score"
    assert chain.calls == 0
    _assert_private(spans)
    assert response.abstention_reason is AbstentionReason.LOW_RETRIEVAL_SCORE


@pytest.mark.parametrize("mode", [RetrievalMode.DENSE, RetrievalMode.HYBRID])
def test_ca3_modos_sin_reranker_no_emiten_stage_rerank(memory_tracing, mode) -> None:
    provider, exporter = memory_tracing
    engine, _, _, _ = make_engine(mode=mode, tracer_provider=provider)

    engine.answer(QueryRequest(query="consulta de prueba", mode=mode))
    spans = _spans(exporter)

    assert "stage.retrieval" in spans
    assert "stage.gate" in spans
    assert "stage.rerank" not in spans


@pytest.mark.parametrize("kind", ["exception", "parsed_none"])
def test_ca4_fallo_del_proveedor_marca_provider_error_y_abstiene(memory_tracing, kind) -> None:
    provider, exporter = memory_tracing
    chain = (
        FakeChain(error=RuntimeError("fallo interno")) if kind == "exception" else FakeChain(None)
    )
    if kind == "parsed_none":
        chain.parsed = None
    engine, _, _, _ = make_engine(chain=chain, tracer_provider=provider)

    response = engine.answer(QueryRequest(query="consulta"))
    spans = _spans(exporter)

    assert "stage.llm" in spans
    assert spans["stage.llm"].attributes["error_kind"] == "provider_error"
    assert "stage.verifier" not in spans
    assert spans["finrag.answer"].attributes["abstention_reason"] == "provider_error"
    assert spans["finrag.answer"].attributes["error_kind"] == "provider_error"
    assert response.abstention_reason is AbstentionReason.PROVIDER_ERROR


def test_ca5_llm_declined_no_es_un_error_y_no_invoca_verificador(memory_tracing) -> None:
    provider, exporter = memory_tracing
    engine, _, _, _ = make_engine(chain=make_declined_chain(), tracer_provider=provider)

    response = engine.answer(QueryRequest(query="consulta"))
    spans = _spans(exporter)

    assert "stage.llm" in spans
    assert spans["stage.llm"].attributes["error_kind"] == "none"
    assert "stage.verifier" not in spans
    assert spans["finrag.answer"].attributes["abstention_reason"] == "llm_declined"
    assert spans["finrag.answer"].attributes["error_kind"] == "none"
    assert response.abstention_reason is AbstentionReason.LLM_DECLINED


def test_ca6_error_del_verificador_se_distingue_y_rechazo_se_registra(
    memory_tracing, monkeypatch
) -> None:
    provider, exporter = memory_tracing
    engine, _, _, _ = make_engine(tracer_provider=provider)

    def fail_verify(*args, **kwargs):
        raise RuntimeError("error interno del verificador")

    with monkeypatch.context() as patcher:
        patcher.setattr(engine_module, "verify", fail_verify)
        response = engine.answer(QueryRequest(query="consulta"))
    spans = _spans(exporter)

    assert "stage.verifier" in spans
    assert "finrag.answer" in spans
    assert spans["stage.verifier"].attributes["error_kind"] == "verifier_error"
    assert spans["finrag.answer"].attributes["error_kind"] == "verifier_error"
    assert spans["finrag.answer"].attributes["abstention_reason"] == "provider_error"
    assert response.abstention_reason is AbstentionReason.PROVIDER_ERROR

    exporter.clear()
    monkeypatch.undo()
    engine, _, _, chain = make_engine(tracer_provider=provider)
    # Una cita desconocida hace que el verificador real devuelva passed=False.
    from finrag.contracts.generation import LLMClaim, LLMStructuredAnswer

    chain.parsed = LLMStructuredAnswer(
        status=AnswerStatus.ANSWERED,
        claims=[LLMClaim(text="Afirmación sin respaldo [C9].", citation_ids=["C9"])],
    )
    rejected = engine.answer(QueryRequest(query="consulta"))
    rejected_spans = _spans(exporter)
    assert rejected_spans["stage.verifier"].attributes["verifier.passed"] is False
    assert rejected_spans["finrag.answer"].attributes["abstention_reason"] == (
        "citation_verification_failed"
    )
    assert rejected_spans["finrag.answer"].attributes["error_kind"] == "none"
    assert rejected.abstention_reason is AbstentionReason.CITATION_VERIFICATION_FAILED


def test_ca7_error_de_recuperacion_se_propaga_sin_mensaje_en_la_traza(memory_tracing) -> None:
    provider, exporter = memory_tracing
    searcher = FakeSearcher(error=ConnectionError("detalle interno"))
    engine, _, _, _ = make_engine(searcher=searcher, tracer_provider=provider)

    with pytest.raises(ConnectionError, match="detalle interno"):
        engine.answer(QueryRequest(query="consulta"))

    spans = _spans(exporter)
    assert "finrag.answer" in spans
    root = spans["finrag.answer"]
    assert root.status.status_code is StatusCode.ERROR
    assert root.attributes["exception.type"] == "ConnectionError"
    assert all(
        "detalle interno" not in str(value)
        for span in spans.values()
        for value in span.attributes.values()
    )
    assert all(not span.events for span in spans.values())


def test_ca8_privacidad_en_respuesta_y_abstencion_de_capa_1(memory_tracing) -> None:
    provider, exporter = memory_tracing
    engine, _, _, _ = make_engine(tracer_provider=provider)

    engine.answer(QueryRequest(query=_SENTINEL))
    answered_spans = _spans(exporter)
    assert "finrag.answer" in answered_spans
    _assert_private(answered_spans)
    exporter.clear()

    engine, _, _, _ = make_engine(gate_passed=False, tracer_provider=provider)
    engine.answer(QueryRequest(query=_SENTINEL))
    abstained_spans = _spans(exporter)
    assert "finrag.answer" in abstained_spans
    _assert_private(abstained_spans)


def test_ca9_sin_provider_conserva_respuesta_y_no_muta_el_provider_global() -> None:
    from opentelemetry import trace

    global_type_before = type(trace.get_tracer_provider()).__name__
    assert global_type_before == "ProxyTracerProvider"
    engine, _, _, _ = make_engine(tracer_provider=None)

    response = engine.answer(QueryRequest(query="consulta"))

    assert response.status is AnswerStatus.ANSWERED
    assert response.abstention_reason is None
    assert response.answer.startswith("Las entidades financieras")
    assert type(trace.get_tracer_provider()).__name__ == global_type_before
