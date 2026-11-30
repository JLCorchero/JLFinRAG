"""Contratos de datos públicos (Pydantic v2) compartidos por backend, eval y el esquema OpenAPI."""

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
    RetrievalMetrics,
)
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
from finrag.contracts.legal import LegalChunk, LegalDocument, Norma, SourceFormat, UnitType
from finrag.contracts.retrieval import (
    QueryFilters,
    RetrievalMode,
    RetrievalTrace,
    RetrievedChunk,
    StageLatencies,
)

__all__ = [
    "ABSTENTION_MESSAGE",
    "AbstentionMetrics",
    "AbstentionReason",
    "AnswerStatus",
    "Citation",
    "Claim",
    "EvalCase",
    "EvalCaseResult",
    "EvalCategory",
    "EvalReport",
    "EvalSplit",
    "ExpectedBehavior",
    "FinRAGResponse",
    "GenerationMetrics",
    "LLMStructuredAnswer",
    "LatencyMetrics",
    "LegalChunk",
    "LegalDocument",
    "Norma",
    "QueryFilters",
    "RetrievalMetrics",
    "RetrievalMode",
    "RetrievalTrace",
    "RetrievedChunk",
    "SourceFormat",
    "StageLatencies",
    "UnitType",
    "VerificationResult",
]
