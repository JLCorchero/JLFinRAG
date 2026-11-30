"""Contratos de generación: JSON estricto del LLM y respuesta pública de la API.

Dos modelos a propósito:
* ``LLMStructuredAnswer`` es la *única* forma que puede emitir el LLM (Structured Outputs).
* ``FinRAGResponse`` es lo que devuelve la API, tras ejecutar el verificador determinista.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

from finrag.contracts.retrieval import CitationId, RetrievalTrace

ABSTENTION_MESSAGE = (
    "No lo sé: no he encontrado respaldo suficiente en el corpus normativo para responder "
    "con garantías."
)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"


class AbstentionReason(StrEnum):
    LOW_RETRIEVAL_SCORE = "low_retrieval_score"  # capa 1 (pre-LLM, gate tau)
    CITATION_VERIFICATION_FAILED = "citation_verification_failed"  # capa 2 (post-LLM)
    LLM_DECLINED = "llm_declined"  # el propio LLM devolvió status=abstained
    PROVIDER_ERROR = "provider_error"  # fallaron todos los proveedores / JSON inválido


class Claim(BaseModel):
    """Afirmación atómica; debe estar respaldada por >=1 fragmento recuperado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]
    citation_ids: list[CitationId] = Field(min_length=1)


class LLMStructuredAnswer(BaseModel):
    """Esquema JSON impuesto al LLM (temperature=0)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: AnswerStatus
    answer: str
    claims: list[Claim] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.status is AnswerStatus.ANSWERED and not self.claims:
            raise ValueError("una respuesta contestada necesita al menos una afirmación")
        return self


class Citation(BaseModel):
    """Cita resuelta que se envía a la UI (Inspector de Evidencia)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_id: CitationId
    chunk_id: str
    label: str = Field(description="p. ej. 'DORA · Art. 19.4'")
    text: str = Field(description="Texto literal del fragmento.")
    url_oficial: HttpUrl


class VerificationResult(BaseModel):
    """Salida del verificador determinista post-LLM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    unknown_citation_ids: list[str] = Field(default_factory=list)
    unsupported_claims: list[int] = Field(
        default_factory=list, description="Índices de afirmaciones sin cita válida."
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        has_errors = bool(self.unknown_citation_ids or self.unsupported_claims)
        if self.passed == has_errors:
            raise ValueError("passed debe ser True si y solo si no hay errores de verificación")
        return self


class FinRAGResponse(BaseModel):
    """Respuesta pública de ``POST /api/query``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str
    query: str
    status: AnswerStatus
    answer: str
    claims: list[Claim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    abstention_reason: AbstentionReason | None = None
    retrieval_trace: RetrievalTrace
    verification: VerificationResult | None = Field(
        default=None, description="None si nunca se llamó al LLM (abstención de capa 1)."
    )
    llm_provider: str | None = None
    llm_model: str | None = None
    latency_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        if self.status is AnswerStatus.ANSWERED:
            if self.abstention_reason is not None:
                raise ValueError("una respuesta contestada no puede tener abstention_reason")
            if not self.claims:
                raise ValueError("una respuesta contestada necesita al menos una afirmación")
            if self.verification is None or not self.verification.passed:
                raise ValueError("una respuesta contestada requiere verificación superada")
            if not self.retrieval_trace.gate_passed:
                raise ValueError("no se puede contestar si el gate de recuperación no se superó")
            cited = {cid for claim in self.claims for cid in claim.citation_ids}
            resolved = {c.citation_id for c in self.citations}
            retrieved = set(self.retrieval_trace.by_citation_id())
            if not cited <= resolved:
                raise ValueError(f"citation_ids sin resolver: {sorted(cited - resolved)}")
            if not resolved <= retrieved:
                missing = sorted(resolved - retrieved)
                raise ValueError(f"citas que no están entre los fragmentos recuperados: {missing}")
        else:
            if self.abstention_reason is None:
                raise ValueError("una abstención necesita abstention_reason")
            if self.claims or self.citations:
                raise ValueError("una abstención no puede llevar afirmaciones ni citas")
            if (
                self.abstention_reason is AbstentionReason.LOW_RETRIEVAL_SCORE
                and self.verification is not None
            ):
                raise ValueError("la abstención de capa 1 no llama al LLM (verification=None)")
            if self.abstention_reason is AbstentionReason.CITATION_VERIFICATION_FAILED and (
                self.verification is None or self.verification.passed
            ):
                raise ValueError("citation_verification_failed requiere una verificación fallida")
        return self
