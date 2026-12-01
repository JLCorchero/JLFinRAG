"""Constructores de fábrica para crear instancias válidas en los tests unitarios."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from finrag.contracts.api import HealthResponse, QueryRequest
from finrag.contracts.eval import (
    AbstentionMetrics,
    EvalCase,
    EvalCaseResult,
    EvalCategory,
    EvalReport,
    EvalSplit,
    ExpectedBehavior,
    GenerationMetrics,
    LatencyMetrics,
    MetricCI,
    RetrievalMetrics,
)
from finrag.contracts.generation import (
    ABSTENTION_MESSAGE,
    AbstentionReason,
    AnswerStatus,
    Citation,
    Claim,
    FinRAGResponse,
    GenerationTrace,
    LLMClaim,
    LLMStructuredAnswer,
    ProviderAttempt,
    ProviderOutcome,
    VerificationResult,
    render_answer,
)
from finrag.contracts.legal import LegalChunk, LegalDocument, Norma, SourceFormat, UnitType
from finrag.contracts.retrieval import (
    QueryFilters,
    RetrievalMode,
    RetrievalTrace,
    RetrievedChunk,
    StageLatencies,
)


def make_document(**overrides: Any) -> LegalDocument:
    """Construye un ``LegalDocument`` válido permitiendo sobrescribir cualquier campo."""
    defaults: dict[str, Any] = {
        "norma": Norma.DORA,
        "doc_id": "32022R2554",
        "short_label": "DORA",
        "title": "Reglamento (UE) 2022/2554 sobre la resiliencia operativa digital",
        "issuer": "Parlamento Europeo y Consejo de la UE",
        "publication_date": date(2022, 12, 27),
        "fecha_aplicacion": date(2025, 1, 17),
        "url_oficial": "https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
        "source_url": "https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32022R2554",
        "source_format": SourceFormat.EURLEX_HTML,
        "prefer_consolidated": False,
        "language": "es",
        "unit_type": UnitType.ARTICULO,
    }
    defaults.update(overrides)
    return LegalDocument(**defaults)


def make_chunk(**overrides: Any) -> LegalChunk:
    """Construye un ``LegalChunk`` válido derivando IDs y hash salvo que se sobrescriban."""
    defaults: dict[str, Any] = {
        "doc_id": "32022R2554",
        "norma": Norma.DORA,
        "short_label": "DORA",
        "unit_type": UnitType.ARTICULO,
        "unit_id": "art-19",
        "titulo": "Título III",
        "capitulo": "Capítulo III",
        "seccion": None,
        "articulo": "19",
        "apartado": "4",
        "heading": "Notificación de incidentes graves relacionados con las TIC",
        "text": (
            "Las entidades financieras notificarán los incidentes graves relacionados con las TIC."
        ),
        "sub_chunk_index": 0,
        "sub_chunk_total": 1,
        "token_count": 14,
        "fecha_vigencia": date(2025, 1, 17),
        "url_oficial": "https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
        "language": "es",
    }
    defaults.update(overrides)

    # Deriva identificadores y hash solo si no se pasaron explícitamente en los overrides.
    if "chunk_id" not in defaults:
        defaults["chunk_id"] = LegalChunk.make_chunk_id(
            str(defaults["doc_id"]),
            str(defaults["unit_id"]),
            int(defaults["sub_chunk_index"]),
        )
    if "article_id" not in defaults:
        norma = defaults["norma"]
        norma_val = norma.value if isinstance(norma, Norma) else norma
        defaults["article_id"] = f"{norma_val}:{defaults['unit_id']}"
    if "content_hash" not in defaults:
        text_val = str(defaults["text"]).strip()
        defaults["content_hash"] = LegalChunk.hash_text(text_val)

    return LegalChunk(**defaults)


def make_retrieved(**overrides: Any) -> RetrievedChunk:
    """Construye un ``RetrievedChunk`` válido."""
    defaults: dict[str, Any] = {
        "citation_id": "C1",
        "dense_score": 0.85,
        "dense_rank": 1,
        "sparse_score": 0.72,
        "sparse_rank": 1,
        "rrf_score": 0.032,
        "rrf_rank": 1,
        "rerank_score": 0.91,
        "final_rank": 1,
    }
    defaults.update(overrides)
    if "chunk" not in defaults:
        defaults["chunk"] = make_chunk()
    return RetrievedChunk(**defaults)


def make_trace(**overrides: Any) -> RetrievalTrace:
    """Construye un ``RetrievalTrace`` válido acorde con las invariantes de su modo."""
    mode = RetrievalMode(overrides.get("mode", RetrievalMode.HYBRID_RERANK))
    final = overrides.get("final", [make_retrieved()])
    candidates = overrides.get("candidates", list(final))

    defaults: dict[str, Any] = {
        "query": "¿Qué plazo fija DORA para notificar incidentes graves?",
        "mode": mode,
        "filters": QueryFilters(),
        "embedding_model": "BAAI/bge-m3",
        "top_k_candidates": 20,
        "top_k_final": 5,
        "candidates": candidates,
        "final": final,
        "latencies": StageLatencies(
            embed_ms=12.5,
            search_ms=8.3,
            rerank_ms=42.0 if mode is RetrievalMode.HYBRID_RERANK else None,
        ),
    }

    if mode is RetrievalMode.HYBRID_RERANK:
        tau = overrides.get("tau", 0.5)
        if "max_rerank_score" in overrides:
            max_score = overrides["max_rerank_score"]
        else:
            scores = [c.rerank_score for c in final if c.rerank_score is not None]
            max_score = max(scores) if scores else None
        defaults["reranker_model"] = "BAAI/bge-reranker-v2-m3"
        defaults["tau"] = tau
        defaults["max_rerank_score"] = max_score
        defaults["gate_passed"] = max_score is not None and tau is not None and max_score >= tau
    else:
        defaults["reranker_model"] = None
        defaults["tau"] = None
        defaults["max_rerank_score"] = None
        defaults["gate_passed"] = bool(final)

    defaults.update(overrides)
    return RetrievalTrace(**defaults)


def make_llm_answer(**overrides: Any) -> LLMStructuredAnswer:
    """Construye un ``LLMStructuredAnswer`` válido (por defecto en estado ``ANSWERED``)."""
    status = AnswerStatus(overrides.get("status", AnswerStatus.ANSWERED))
    defaults: dict[str, Any] = {
        "status": status,
        "claims": (
            [
                LLMClaim(
                    text=(
                        "Las entidades financieras notificarán los incidentes graves "
                        "relacionados con las TIC [C1]."
                    ),
                    citation_ids=["C1"],
                )
            ]
            if status is AnswerStatus.ANSWERED
            else []
        ),
    }
    defaults.update(overrides)
    return LLMStructuredAnswer(**defaults)


def make_response(**overrides: Any) -> FinRAGResponse:
    """Construye un ``FinRAGResponse`` válido (por defecto en estado ``ANSWERED``)."""
    status = AnswerStatus(overrides.get("status", AnswerStatus.ANSWERED))
    trace = overrides.get("retrieval_trace")

    if status is AnswerStatus.ANSWERED:
        if trace is None:
            trace = make_trace()
        first = trace.final[0]
        claims = overrides.get(
            "claims",
            [
                Claim(
                    text=(
                        "Las entidades financieras notificarán los incidentes graves "
                        "relacionados con las TIC."
                    ),
                    citation_ids=[first.citation_id],
                )
            ],
        )
        citations = overrides.get(
            "citations",
            [
                Citation(
                    citation_id=first.citation_id,
                    chunk_id=first.chunk.chunk_id,
                    label=first.chunk.citation_label,
                    text=first.chunk.text,
                    url_oficial=first.chunk.url_oficial,
                )
            ],
        )
        defaults: dict[str, Any] = {
            "request_id": "req-001",
            "query": trace.query,
            "status": AnswerStatus.ANSWERED,
            "answer": render_answer(claims) if claims else "Respuesta vacía.",
            "claims": claims,
            "citations": citations,
            "abstention_reason": None,
            "retrieval_trace": trace,
            "verification": VerificationResult(passed=True),
            "generation": GenerationTrace(
                llm_ms=145.0,
                verify_ms=2.1,
                attempts=[
                    ProviderAttempt(
                        provider="gemini",
                        model="gemini-3.8-flash",
                        outcome=ProviderOutcome.OK,
                        latency_ms=145.0,
                        http_status=200,
                    )
                ],
                prompt_version="v1",
            ),
            "llm_provider": "google_ai_studio",
            "llm_model": "gemini-3.8-flash",
            "latency_ms": 215.4,
        }
    else:
        reason = overrides.get("abstention_reason", AbstentionReason.LOW_RETRIEVAL_SCORE)
        if trace is None:
            if reason is AbstentionReason.LOW_RETRIEVAL_SCORE:
                low_chunk = make_retrieved(rerank_score=0.2)
                trace = make_trace(
                    final=[low_chunk], tau=0.5, max_rerank_score=0.2, gate_passed=False
                )
            else:
                trace = make_trace()
        verification = (
            VerificationResult(passed=False, unknown_citation_ids=["C99"])
            if reason is AbstentionReason.CITATION_VERIFICATION_FAILED
            else None
        )
        is_layer1 = reason is AbstentionReason.LOW_RETRIEVAL_SCORE
        if is_layer1:
            generation = None
        elif reason is AbstentionReason.CITATION_VERIFICATION_FAILED:
            generation = GenerationTrace(
                llm_ms=120.0,
                verify_ms=1.5,
                attempts=[
                    ProviderAttempt(
                        provider="gemini",
                        model="gemini-3.8-flash",
                        outcome=ProviderOutcome.OK,
                        latency_ms=120.0,
                        http_status=200,
                    )
                ],
                prompt_version="v1",
            )
        else:
            outcome = (
                ProviderOutcome.RETRYABLE_ERROR
                if reason is AbstentionReason.PROVIDER_ERROR
                else ProviderOutcome.OK
            )
            generation = GenerationTrace(
                llm_ms=110.0,
                verify_ms=None,
                attempts=[
                    ProviderAttempt(
                        provider="gemini",
                        model="gemini-3.8-flash",
                        outcome=outcome,
                        latency_ms=110.0,
                        http_status=429 if reason is AbstentionReason.PROVIDER_ERROR else 200,
                    )
                ],
                prompt_version="v1",
            )
        without_provider = is_layer1 or reason is AbstentionReason.PROVIDER_ERROR
        defaults = {
            "request_id": "req-002",
            "query": trace.query,
            "status": AnswerStatus.ABSTAINED,
            "answer": ABSTENTION_MESSAGE,
            "claims": [],
            "citations": [],
            "abstention_reason": reason,
            "retrieval_trace": trace,
            "verification": verification,
            "generation": generation,
            "llm_provider": None if without_provider else "google_ai_studio",
            "llm_model": None if without_provider else "gemini-3.8-flash",
            "latency_ms": 65.0,
        }

    defaults.update(overrides)
    return FinRAGResponse(**defaults)


def make_eval_case(**overrides: Any) -> EvalCase:
    """Construye un ``EvalCase`` válido ajustando valores por defecto según comportamiento."""
    behavior = ExpectedBehavior(overrides.get("expected_behavior", ExpectedBehavior.ANSWER))
    category = EvalCategory(overrides.get("category", EvalCategory.LOOKUP))

    if behavior is ExpectedBehavior.ANSWER:
        is_multi = category is EvalCategory.MULTI_NORMA
        defaults: dict[str, Any] = {
            "case_id": "DORA-001",
            "question": "¿Cuál es la obligación principal del artículo 19 de DORA?",
            "category": category,
            "expected_behavior": ExpectedBehavior.ANSWER,
            "split": EvalSplit.TEST,
            "gold_article_ids": (
                ["DORA:art-19", "DORA_RTS_INCIDENTS:art-1"] if is_multi else ["DORA:art-19"]
            ),
            "normas_involved": (
                [Norma.DORA, Norma.DORA_RTS_INCIDENTS] if is_multi else [Norma.DORA]
            ),
            "reference_answer": (
                "Notificar los incidentes graves relacionados con las TIC "
                "a la autoridad competente."
            ),
        }
    else:
        defaults = {
            "case_id": "OOC-001",
            "question": "¿Cuál es el tipo del IVA aplicable en España a los libros electrónicos?",
            "category": EvalCategory.OUT_OF_CORPUS if "category" not in overrides else category,
            "expected_behavior": ExpectedBehavior.ABSTAIN,
            "split": EvalSplit.TEST,
            "gold_article_ids": [],
            "normas_involved": [],
            "reference_answer": None,
        }

    defaults.update(overrides)
    return EvalCase(**defaults)


def make_eval_report(**overrides: Any) -> EvalReport:
    """Construye un ``EvalReport`` válido."""
    mode = RetrievalMode(overrides.get("mode", RetrievalMode.HYBRID_RERANK))
    per_case = overrides.get(
        "per_case",
        [
            EvalCaseResult(
                case_id="DORA-001",
                category=EvalCategory.LOOKUP,
                retrieved_article_ids=["DORA:art-19"],
                abstained=False,
                abstention_reason=None,
                correct_behavior=True,
                cited_article_ids=["DORA:art-19"],
                max_rerank_score=0.91 if mode is RetrievalMode.HYBRID_RERANK else None,
                latency_ms=180.0,
            )
        ],
    )
    defaults: dict[str, Any] = {
        "run_id": "run-2026-11-30-001",
        "created_at": datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        "git_sha": "abc1234",
        "dataset_version": "v1.0",
        "split": EvalSplit.TEST,
        "mode": mode,
        "tau": 0.55 if mode is RetrievalMode.HYBRID_RERANK else None,
        "embedding_model": "BAAI/bge-m3",
        "reranker_model": (
            "BAAI/bge-reranker-v2-m3" if mode is RetrievalMode.HYBRID_RERANK else None
        ),
        "llm_model": "gemini-3.8-flash",
        "generator_provider": "google_ai_studio",
        "judge_provider": "groq",
        "judge_llm_model": "llama-3.3-70b-versatile",
        "n_cases": len(per_case),
        "retrieval": RetrievalMetrics(recall_at_5=0.9, mrr=0.85, ndcg_at_5=0.88),
        "generation": GenerationMetrics(
            faithfulness=0.95,
            answer_relevancy=0.92,
            citation_precision=1.0,
            citation_recall=0.9,
        ),
        "abstention": AbstentionMetrics(precision=0.9, recall=0.85, f1=0.87),
        "latency": LatencyMetrics(p50_ms=120.0, p95_ms=340.0),
        "confidence_intervals": {
            "recall_at_5": MetricCI(low=0.82, high=0.96),
        },
        "per_case": per_case,
    }
    defaults.update(overrides)
    return EvalReport(**defaults)


def make_query_request(**overrides: Any) -> QueryRequest:
    """Construye una petición ``QueryRequest`` válida."""
    defaults: dict[str, Any] = {
        "query": "¿Qué plazo fija DORA para notificar incidentes graves?",
        "filters": QueryFilters(),
        "mode": RetrievalMode.HYBRID_RERANK,
    }
    defaults.update(overrides)
    return QueryRequest(**defaults)


def make_health_response(**overrides: Any) -> HealthResponse:
    """Construye una respuesta ``HealthResponse`` válida."""
    defaults: dict[str, Any] = {
        "status": "ok",
        "version": "0.1.0",
        "qdrant_ok": True,
        "collection_points": 1240,
        "embedding_model": "BAAI/bge-m3",
        "reranker_model": "BAAI/bge-reranker-v2-m3",
        "llm_primary": "gemini-3.8-flash",
        "llm_active_provider": "google_ai_studio",
    }
    defaults.update(overrides)
    return HealthResponse(**defaults)
