"""Motor extremo a extremo ``FinRAGEngine`` (T3.6; D3, D4, D5, D6, D7)."""

from __future__ import annotations

import logging
import math
import time
import uuid
from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from opentelemetry.trace import (
    NoOpTracerProvider,
    Span,
    Status,
    StatusCode,
    TracerProvider,
)

from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    FinRAGResponse,
    GenerationTrace,
    LLMStructuredAnswer,
    ProviderAttempt,
    render_answer,
)
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace
from finrag.generation.prompt import PROMPT_VERSION, build_messages
from finrag.generation.providers import ChainResult
from finrag.generation.verifier import verify

logger = logging.getLogger(__name__)


@runtime_checkable
class RetrieverProtocol(Protocol):
    """Interfaz mínima del recuperador consumido por ``FinRAGEngine``."""

    def retrieve(
        self,
        query: str,
        filters: QueryFilters = ...,
        mode: RetrievalMode = ...,
        tau: float | None = None,
    ) -> RetrievalTrace: ...


@runtime_checkable
class ChainProtocol(Protocol):
    """Interfaz mínima de la cadena LLM consumida por ``FinRAGEngine``."""

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[LLMStructuredAnswer] = LLMStructuredAnswer,
    ) -> ChainResult: ...


class FinRAGEngine:
    """Orquesta recuperación, gate de capa 1, generación LLM y verificación de citas.

    Flujo por petición:
    ``retrieve`` -> gate capa 1 (``low_retrieval_score``, sin llamar al LLM) ->
    ``build_messages`` -> ``FallbackChain`` (con caché por proveedor, D7) ->
    ``provider_error`` si ``parsed is None`` -> ``llm_declined`` si
    ``status == abstained`` -> ``verify`` -> ``citation_verification_failed`` o
    ``answered`` con ``render_answer``.

    Política de excepciones:
    * El motor nunca propaga errores de la fase de generación ni del verificador:
      cualquier excepción inesperada en la cadena LLM o en ``verify`` se degrada
      a ``AbstentionReason.PROVIDER_ERROR`` con un registro de log libre de datos
      del usuario y de los fragmentos.
    * Las excepciones lanzadas por ``retriever.retrieve`` **sí se propagan** al
      llamante, ya que representan fallos de infraestructura (Qdrant/embedder/reranker)
      o configuración inválida de recuperación, no fallos del LLM.
    """

    def __init__(
        self,
        retriever: RetrieverProtocol,
        chain: ChainProtocol,
        *,
        tau: float | None,
        prompt_version: str = PROMPT_VERSION,
        tracer_provider: TracerProvider | None = None,
    ) -> None:
        """Inicializa el motor RAG.

        Args:
            retriever: Recuperador conforme a ``RetrieverProtocol``.
            chain: Cadena de proveedores LLM conforme a ``ChainProtocol``.
            tau: Umbral de corte del reranker en ``[0, 1]`` o ``None``. Con
                ``tau=None`` y ``mode=HYBRID_RERANK``, el motor delega en el
                ``rerank_tau`` configurado en el ``retriever``; si este también
                es ``None``, ``retriever.retrieve`` lanzará ``ValueError`` y se
                propagará al llamante sin invocar al LLM.
            prompt_version: Versión de plantilla incluida en ``GenerationTrace``.
        """
        if tau is not None and (not math.isfinite(tau) or not 0.0 <= tau <= 1.0):
            raise ValueError("El umbral tau debe estar en el rango [0, 1]")
        self._retriever = retriever
        self._chain = chain
        self._tau = tau
        self._prompt_version = prompt_version
        provider = tracer_provider if tracer_provider is not None else NoOpTracerProvider()
        self._tracer = provider.get_tracer("finrag")

    def _provider_error_response(
        self,
        *,
        request_id: str,
        trace: RetrievalTrace,
        llm_ms: float,
        attempts: list[ProviderAttempt],
        t_start: float,
    ) -> FinRAGResponse:
        return FinRAGResponse(
            request_id=request_id,
            query=trace.query,
            status=AnswerStatus.ABSTAINED,
            answer=ABSTENTION_MESSAGE,
            claims=[],
            citations=[],
            abstention_reason=AbstentionReason.PROVIDER_ERROR,
            retrieval_trace=trace,
            verification=None,
            generation=GenerationTrace(
                llm_ms=llm_ms,
                verify_ms=None,
                attempts=attempts,
                prompt_version=self._prompt_version,
            ),
            llm_provider=None,
            llm_model=None,
            latency_ms=(time.perf_counter() - t_start) * 1000.0,
        )

    def answer(self, request: QueryRequest) -> FinRAGResponse:
        """Ejecuta el pipeline completo para ``request`` y devuelve un ``FinRAGResponse``."""
        t_start = time.perf_counter()
        request_id = str(uuid.uuid4())
        with self._tracer.start_as_current_span(
            "finrag.answer",
            record_exception=False,
            set_status_on_exception=False,
        ) as root_span:
            root_span.set_attribute("finrag.request_id", request_id)
            root_span.set_attribute("finrag.mode", request.mode.value)
            root_span.set_attribute("error_kind", "none")
            try:
                response = self._answer_with_spans(request, request_id, t_start, root_span)
            except Exception as exc:
                root_span.set_status(Status(StatusCode.ERROR))
                root_span.set_attribute("exception.type", type(exc).__name__)
                raise

            root_span.set_attribute("finrag.status", response.status.value)
            reason = response.abstention_reason
            root_span.set_attribute(
                "abstention_reason", reason.value if reason is not None else "none"
            )
            return response

    def _answer_with_spans(
        self,
        request: QueryRequest,
        request_id: str,
        t_start: float,
        root_span: Span,
    ) -> FinRAGResponse:
        effective_tau = self._tau if request.mode is RetrievalMode.HYBRID_RERANK else None
        # Una excepción aquí se propaga: el span raíz solo conserva su tipo, nunca el mensaje.
        trace = self._retriever.retrieve(
            request.query,
            filters=request.filters,
            mode=request.mode,
            tau=effective_tau,
        )

        with self._tracer.start_as_current_span("stage.gate") as gate_span:
            gate_span.set_attribute("gate.passed", trace.gate_passed)
            if trace.tau is not None:
                gate_span.set_attribute("gate.tau", trace.tau)
            if trace.max_rerank_score is not None:
                gate_span.set_attribute("gate.max_rerank_score", trace.max_rerank_score)

        if not trace.gate_passed:
            return FinRAGResponse(
                request_id=request_id,
                query=trace.query,
                status=AnswerStatus.ABSTAINED,
                answer=ABSTENTION_MESSAGE,
                claims=[],
                citations=[],
                abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
                retrieval_trace=trace,
                verification=None,
                generation=None,
                llm_provider=None,
                llm_model=None,
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        t_llm = time.perf_counter()
        try:
            with self._tracer.start_as_current_span(
                "stage.llm",
                record_exception=False,
                set_status_on_exception=False,
            ) as llm_span:
                try:
                    messages = build_messages(trace.query, trace.final)
                    chain_result = self._chain.complete(messages)
                except Exception:
                    llm_span.set_attribute("llm.attempts", 0)
                    llm_span.set_attribute("error_kind", "provider_error")
                    root_span.set_attribute("error_kind", "provider_error")
                    raise
                attempts = list(chain_result.attempts)
                llm_span.set_attribute("llm.attempts", len(attempts))
                if chain_result.provider is not None:
                    llm_span.set_attribute("llm.provider", chain_result.provider)
                if chain_result.model is not None:
                    llm_span.set_attribute("llm.model", chain_result.model)
                if chain_result.parsed is None:
                    llm_span.set_attribute("error_kind", "provider_error")
                    root_span.set_attribute("error_kind", "provider_error")
                else:
                    llm_span.set_attribute("error_kind", "none")
        except Exception as exc:
            llm_ms = (time.perf_counter() - t_llm) * 1000.0
            logger.warning("Fallo inesperado en la cadena LLM (%s).", type(exc).__name__)
            return self._provider_error_response(
                request_id=request_id,
                trace=trace,
                llm_ms=llm_ms,
                attempts=[],
                t_start=t_start,
            )

        llm_ms = (time.perf_counter() - t_llm) * 1000.0
        if chain_result.parsed is None:
            return self._provider_error_response(
                request_id=request_id,
                trace=trace,
                llm_ms=llm_ms,
                attempts=attempts,
                t_start=t_start,
            )

        if chain_result.parsed.status is AnswerStatus.ABSTAINED:
            return FinRAGResponse(
                request_id=request_id,
                query=trace.query,
                status=AnswerStatus.ABSTAINED,
                answer=ABSTENTION_MESSAGE,
                claims=[],
                citations=[],
                abstention_reason=AbstentionReason.LLM_DECLINED,
                retrieval_trace=trace,
                verification=None,
                generation=GenerationTrace(
                    llm_ms=llm_ms,
                    verify_ms=None,
                    attempts=attempts,
                    prompt_version=self._prompt_version,
                ),
                llm_provider=chain_result.provider,
                llm_model=chain_result.model,
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        t_verify = time.perf_counter()
        try:
            with self._tracer.start_as_current_span(
                "stage.verifier",
                record_exception=False,
                set_status_on_exception=False,
            ) as verifier_span:
                try:
                    outcome = verify(chain_result.parsed, trace)
                except Exception:
                    verifier_span.set_attribute("error_kind", "verifier_error")
                    root_span.set_attribute("error_kind", "verifier_error")
                    raise
                verifier_span.set_attribute("verifier.passed", outcome.result.passed)
                verifier_span.set_attribute("error_kind", "none")
        except Exception as exc:
            logger.warning("Fallo inesperado en el verificador de citas (%s).", type(exc).__name__)
            return self._provider_error_response(
                request_id=request_id,
                trace=trace,
                llm_ms=llm_ms,
                attempts=attempts,
                t_start=t_start,
            )
        verify_ms = (time.perf_counter() - t_verify) * 1000.0

        generation = GenerationTrace(
            llm_ms=llm_ms,
            verify_ms=verify_ms,
            attempts=attempts,
            prompt_version=self._prompt_version,
        )

        if not outcome.result.passed:
            return FinRAGResponse(
                request_id=request_id,
                query=trace.query,
                status=AnswerStatus.ABSTAINED,
                answer=ABSTENTION_MESSAGE,
                claims=[],
                citations=[],
                abstention_reason=AbstentionReason.CITATION_VERIFICATION_FAILED,
                retrieval_trace=trace,
                verification=outcome.result,
                generation=generation,
                llm_provider=chain_result.provider,
                llm_model=chain_result.model,
                latency_ms=(time.perf_counter() - t_start) * 1000.0,
            )

        return FinRAGResponse(
            request_id=request_id,
            query=trace.query,
            status=AnswerStatus.ANSWERED,
            answer=render_answer(outcome.claims),
            claims=outcome.claims,
            citations=outcome.citations,
            abstention_reason=None,
            retrieval_trace=trace,
            verification=outcome.result,
            generation=generation,
            llm_provider=chain_result.provider,
            llm_model=chain_result.model,
            latency_ms=(time.perf_counter() - t_start) * 1000.0,
        )
