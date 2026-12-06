"""Contratos de evaluación: casos del dataset dorado e informes reproducibles."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from finrag.contracts.generation import AbstentionReason
from finrag.contracts.legal import NonEmptyStr, Norma, OptionalStr
from finrag.contracts.retrieval import RetrievalMode

Ratio = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
CASE_ID_PATTERN = r"^[A-Z]{2,4}-\d{3}$"
CaseId = Annotated[str, StringConstraints(pattern=CASE_ID_PATTERN)]
GOLD_ARTICLE_ID_PATTERN = r"^[A-Z0-9_]+:[a-z0-9]+(?:-[a-z0-9]+)*$"
GoldArticleId = Annotated[str, StringConstraints(pattern=GOLD_ARTICLE_ID_PATTERN)]


class EvalCategory(StrEnum):
    """Mezcla del dataset dorado (AGENTS.md §1.5): 40/25/20/15 %."""

    LOOKUP = "lookup"
    MULTI_NORMA = "multi_norma"
    OUT_OF_CORPUS = "out_of_corpus"
    ADVERSARIAL = "adversarial"


class ExpectedBehavior(StrEnum):
    ANSWER = "answer"
    ABSTAIN = "abstain"


class EvalSplit(StrEnum):
    """tau se calibra SOLO en ``calibration``; las métricas se reportan en ``test``."""

    CALIBRATION = "calibration"
    TEST = "test"


class EvalCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: CaseId
    question: Annotated[str, StringConstraints(min_length=5, strip_whitespace=True)]
    category: EvalCategory
    expected_behavior: ExpectedBehavior
    split: EvalSplit
    gold_article_ids: list[GoldArticleId] = Field(
        default_factory=list, description="article_id padre, p. ej. 'DORA:art-19'."
    )
    normas_involved: list[Norma] = Field(default_factory=list)
    reference_answer: OptionalStr = None
    notes: OptionalStr = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.expected_behavior is ExpectedBehavior.ANSWER:
            if not self.gold_article_ids:
                raise ValueError("los casos contestables necesitan gold_article_ids")
            if not self.reference_answer:
                raise ValueError("los casos contestables necesitan reference_answer")
        elif self.gold_article_ids:
            raise ValueError("los casos de abstención no pueden tener gold_article_ids")
        if self.category is EvalCategory.OUT_OF_CORPUS and (
            self.expected_behavior is not ExpectedBehavior.ABSTAIN
        ):
            raise ValueError("los casos out_of_corpus deben esperar abstención")
        if self.category is EvalCategory.MULTI_NORMA and len(set(self.normas_involved)) < 2:
            raise ValueError("los casos multi_norma necesitan >=2 normas distintas")

        valid_normas = {n.value for n in Norma}
        gold_normas: set[Norma] = set()
        for gid in self.gold_article_ids:
            prefix = gid.split(":", 1)[0]
            if prefix not in valid_normas:
                raise ValueError(f"prefijo de norma inválido en gold_article_id: '{prefix}'")
            gold_normas.add(Norma(prefix))

        if not gold_normas <= set(self.normas_involved):
            raise ValueError("los prefijos de gold_article_ids deben figurar en normas_involved")

        if (
            self.category is EvalCategory.MULTI_NORMA
            and self.expected_behavior is ExpectedBehavior.ANSWER
            and len(gold_normas) < 2
        ):
            raise ValueError(
                "los casos multi_norma contestables requieren >=2 normas distintas "
                "en gold_article_ids"
            )
        return self

    @property
    def in_tau_calibration(self) -> bool:
        """Indica si el caso entra en la calibración de tau (excluye adversariales)."""
        return self.split is EvalSplit.CALIBRATION and self.category is not EvalCategory.ADVERSARIAL


class EvalCaseResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: CaseId
    category: EvalCategory
    retrieved_article_ids: list[GoldArticleId]
    abstained: bool
    abstention_reason: AbstentionReason | None = None
    correct_behavior: bool
    cited_article_ids: list[GoldArticleId] = Field(default_factory=list)
    max_rerank_score: Ratio | None = None
    latency_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _check_abstention(self) -> Self:
        if self.abstained != (self.abstention_reason is not None):
            raise ValueError("abstained debe ser True si y solo si abstention_reason no es None")
        if self.abstained and self.cited_article_ids:
            raise ValueError("un caso con abstención no puede registrar cited_article_ids")
        return self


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

    p50_ms: float = Field(ge=0, allow_inf_nan=False)
    p95_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.p95_ms < self.p50_ms:
            raise ValueError("p95 debe ser >= p50")
        return self


class MetricCI(BaseModel):
    """Intervalo de confianza bootstrap al 95 % (IC95) para una métrica."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    low: float = Field(allow_inf_nan=False)
    high: float = Field(allow_inf_nan=False)

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        if self.low > self.high:
            raise ValueError("low debe ser menor o igual que high")
        return self


class EvalReportSummary(BaseModel):
    """Resumen de una ejecución del ablation, sin ``per_case`` (ADR-005 D2).

    Es lo que sirve ``GET /api/eval/summary``. ``EvalReport`` hereda de él y añade ``per_case``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: NonEmptyStr
    created_at: datetime
    git_sha: OptionalStr = None
    dataset_version: NonEmptyStr
    split: EvalSplit
    mode: RetrievalMode
    tau: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    embedding_model: NonEmptyStr
    reranker_model: OptionalStr = None
    reranker_backend: OptionalStr = None
    llm_model: OptionalStr = None
    generator_provider: OptionalStr = None
    judge_provider: OptionalStr = None
    judge_llm_model: OptionalStr = None
    n_cases: int = Field(ge=1)
    retrieval: RetrievalMetrics
    generation: GenerationMetrics | None = None
    abstention: AbstentionMetrics | None = None
    latency: LatencyMetrics
    confidence_intervals: dict[str, MetricCI] = Field(default_factory=dict)
    deterministic_generation_failures: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_config(self) -> Self:
        if self.mode is RetrievalMode.HYBRID_RERANK:
            if self.tau is None:
                raise ValueError("los informes hybrid_rerank deben registrar tau")
            if self.reranker_model is None:
                raise ValueError("los informes hybrid_rerank deben registrar reranker_model")
        elif (
            self.tau is not None
            or self.reranker_model is not None
            or self.reranker_backend is not None
        ):
            raise ValueError(
                "los informes dense e hybrid no admiten tau, reranker_model ni reranker_backend"
            )
        if self.generation is not None and (
            self.generation.faithfulness is not None or self.generation.answer_relevancy is not None
        ):
            if self.judge_provider is None:
                raise ValueError(
                    "las métricas RAGAS (faithfulness/answer_relevancy) requieren judge_provider"
                )
            if self.judge_llm_model is None:
                raise ValueError(
                    "las métricas RAGAS (faithfulness/answer_relevancy) requieren judge_llm_model"
                )
            if (
                self.generator_provider is not None
                and self.judge_provider.casefold() == self.generator_provider.casefold()
            ):
                if self.llm_model is None:
                    raise ValueError(
                        "mismo judge_provider y generator_provider requiere llm_model para "
                        "verificar que el modelo juez es distinto del generador"
                    )
                if self.judge_llm_model.casefold() == self.llm_model.casefold():
                    raise ValueError(
                        f"el modelo juez ({self.judge_llm_model}) debe ser distinto del modelo "
                        f"generador ({self.llm_model}) cuando comparten proveedor"
                    )
        return self


class EvalReport(EvalReportSummary):
    """Una ejecución de una configuración del ablation sobre un split del dataset."""

    per_case: list[EvalCaseResult]

    @model_validator(mode="after")
    def _check_cases(self) -> Self:
        if len(self.per_case) != self.n_cases:
            raise ValueError("n_cases debe ser igual a len(per_case)")
        case_ids = [item.case_id for item in self.per_case]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("los case_id en per_case deben ser únicos")
        return self


class AblationRow(BaseModel):
    """Fila del ablation servida por ``GET /api/eval/summary`` (ADR-005 D2).

    ``status == "final"`` si y solo si hay ``report``; una fila incompleta nunca publica números.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    nivel: Literal["A", "B"]
    fila: NonEmptyStr
    etiqueta: NonEmptyStr
    nota: OptionalStr = None
    status: Literal["final", "incompleta"]
    report: EvalReportSummary | None = None

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        if (self.status == "final") != (self.report is not None):
            raise ValueError("status='final' exige report y status='incompleta' exige report=None")
        return self
