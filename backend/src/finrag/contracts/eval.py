"""Evaluation contracts: golden-dataset cases and reproducible reports."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import RetrievalMode

Ratio = Annotated[float, Field(ge=0.0, le=1.0)]


class EvalCategory(StrEnum):
    """Golden-dataset mix (AGENTS.md §1.5): 40/25/20/15 %."""

    LOOKUP = "lookup"
    MULTI_NORMA = "multi_norma"
    OUT_OF_CORPUS = "out_of_corpus"
    ADVERSARIAL = "adversarial"


class ExpectedBehavior(StrEnum):
    ANSWER = "answer"
    ABSTAIN = "abstain"


class EvalSplit(StrEnum):
    """tau is calibrated ONLY on ``calibration``; metrics are reported on ``test``."""

    CALIBRATION = "calibration"
    TEST = "test"


class EvalCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,4}-\d{3}$")]
    question: Annotated[str, StringConstraints(min_length=5, strip_whitespace=True)]
    category: EvalCategory
    expected_behavior: ExpectedBehavior
    split: EvalSplit
    gold_article_ids: list[str] = Field(
        default_factory=list, description="Parent article_id values, e.g. 'DORA:art-19'."
    )
    normas_involved: list[Norma] = Field(default_factory=list)
    reference_answer: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.expected_behavior is ExpectedBehavior.ANSWER:
            if not self.gold_article_ids:
                raise ValueError("answerable cases need gold_article_ids")
            if not self.reference_answer:
                raise ValueError("answerable cases need a reference_answer")
        elif self.gold_article_ids:
            raise ValueError("abstention cases cannot have gold_article_ids")
        if self.category is EvalCategory.OUT_OF_CORPUS and (
            self.expected_behavior is not ExpectedBehavior.ABSTAIN
        ):
            raise ValueError("out_of_corpus cases must expect abstention")
        if self.category is EvalCategory.MULTI_NORMA and len(set(self.normas_involved)) < 2:
            raise ValueError("multi_norma cases need >=2 distinct normas_involved")
        return self


class EvalCaseResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    retrieved_article_ids: list[str]
    abstained: bool
    correct_behavior: bool
    cited_article_ids: list[str] = Field(default_factory=list)
    latency_ms: float = Field(ge=0)


class RetrievalMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    recall_at_5: Ratio
    mrr: Ratio
    ndcg_at_5: Ratio


class GenerationMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    faithfulness: Ratio | None = None  # RAGAS
    answer_relevancy: Ratio | None = None  # RAGAS
    citation_precision: Ratio
    citation_recall: Ratio


class AbstentionMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    precision: Ratio
    recall: Ratio
    f1: Ratio


class LatencyMetrics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    p50_ms: float = Field(ge=0)
    p95_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.p95_ms < self.p50_ms:
            raise ValueError("p95 must be >= p50")
        return self


class EvalReport(BaseModel):
    """One run of one ablation configuration over one dataset split."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    created_at: datetime
    git_sha: str | None = None
    dataset_version: str
    split: EvalSplit
    mode: RetrievalMode
    tau: float | None = Field(default=None, ge=0.0, le=1.0)
    embedding_model: str
    reranker_model: str | None = None
    llm_model: str | None = None
    n_cases: int = Field(ge=1)
    retrieval: RetrievalMetrics
    generation: GenerationMetrics | None = None
    abstention: AbstentionMetrics | None = None
    latency: LatencyMetrics
    per_case: list[EvalCaseResult]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if len(self.per_case) != self.n_cases:
            raise ValueError("n_cases must equal len(per_case)")
        if self.mode is RetrievalMode.HYBRID_RERANK and self.tau is None:
            raise ValueError("hybrid_rerank reports must record tau")
        return self
