"""Generation contracts: the LLM's strict JSON output and the public API response.

Two models on purpose:
* ``LLMStructuredAnswer`` is the *only* shape the LLM may emit (Structured Outputs).
* ``FinRAGResponse`` is what the API returns, after the deterministic verifier ran.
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
    LOW_RETRIEVAL_SCORE = "low_retrieval_score"  # layer 1 (pre-LLM, tau gate)
    CITATION_VERIFICATION_FAILED = "citation_verification_failed"  # layer 2 (post-LLM)
    LLM_DECLINED = "llm_declined"  # the LLM itself returned status=abstained
    PROVIDER_ERROR = "provider_error"  # all LLM providers failed / invalid JSON


class Claim(BaseModel):
    """An atomic factual statement; must be backed by >=1 retrieved chunk."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]
    citation_ids: list[CitationId] = Field(min_length=1)


class LLMStructuredAnswer(BaseModel):
    """JSON schema enforced on the LLM (temperature=0)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: AnswerStatus
    answer: str
    claims: list[Claim] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.status is AnswerStatus.ANSWERED and not self.claims:
            raise ValueError("an answered response needs at least one claim")
        return self


class Citation(BaseModel):
    """Resolved citation sent to the UI (Evidence Inspector)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_id: CitationId
    chunk_id: str
    label: str = Field(description="e.g. 'DORA · Art. 19.4'")
    text: str = Field(description="Literal chunk text.")
    url_oficial: HttpUrl


class VerificationResult(BaseModel):
    """Output of the deterministic post-LLM verifier."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    unknown_citation_ids: list[str] = Field(default_factory=list)
    unsupported_claims: list[int] = Field(
        default_factory=list, description="Indexes of claims without a valid citation."
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        has_errors = bool(self.unknown_citation_ids or self.unsupported_claims)
        if self.passed == has_errors:
            raise ValueError("passed must be True iff there are no verification errors")
        return self


class FinRAGResponse(BaseModel):
    """Public response of ``POST /api/query``."""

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
        default=None, description="None when the LLM was never called (layer-1 abstention)."
    )
    llm_provider: str | None = None
    llm_model: str | None = None
    latency_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        if self.status is AnswerStatus.ANSWERED:
            if self.abstention_reason is not None:
                raise ValueError("answered responses cannot have an abstention_reason")
            if not self.claims:
                raise ValueError("answered responses need at least one claim")
            if self.verification is None or not self.verification.passed:
                raise ValueError("answered responses require a passed verification")
            if not self.retrieval_trace.gate_passed:
                raise ValueError("cannot answer when the retrieval gate did not pass")
            cited = {cid for claim in self.claims for cid in claim.citation_ids}
            resolved = {c.citation_id for c in self.citations}
            retrieved = set(self.retrieval_trace.by_citation_id())
            if not cited <= resolved:
                raise ValueError(f"unresolved citation ids: {sorted(cited - resolved)}")
            if not resolved <= retrieved:
                missing = sorted(resolved - retrieved)
                raise ValueError(f"citations not in retrieved chunks: {missing}")
        else:
            if self.abstention_reason is None:
                raise ValueError("abstained responses need an abstention_reason")
            if self.claims or self.citations:
                raise ValueError("abstained responses cannot carry claims or citations")
            if (
                self.abstention_reason is AbstentionReason.LOW_RETRIEVAL_SCORE
                and self.verification is not None
            ):
                raise ValueError("layer-1 abstention must not call the LLM (verification=None)")
        return self
