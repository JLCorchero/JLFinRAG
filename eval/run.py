"""Runner reproducible de evaluación y ablation study (Fase 4, T4.4)."""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np

from eval.bootstrap import bootstrap_ci
from eval.config import (
    DEFAULT_DATASET_PATH,
    DEFAULT_REPORTS_DIR,
    INTERMEDIATE_REPORTS_SUBDIR,
    EvalJudgeSettings,
    EvalRunConfig,
    GateSignal,
    JudgeProvider,
    resolve_judge_provider,
    resolve_tau,
)
from eval.dataset import DEFAULT_MANIFEST_PATH, dataset_version, load_dataset
from eval.metrics import (
    abstention_prf,
    citation_precision_recall,
    latency_percentiles,
    mrr,
    ndcg_at_k,
    recall_at_k,
)
from finrag.contracts.api import QueryRequest
from finrag.contracts.eval import (
    AbstentionMetrics,
    EvalCase,
    EvalCaseResult,
    EvalReport,
    EvalSplit,
    ExpectedBehavior,
    GenerationMetrics,
    LatencyMetrics,
    MetricCI,
    RetrievalMetrics,
)
from finrag.contracts.generation import (
    AbstentionReason,
    AnswerStatus,
    FinRAGResponse,
    ProviderOutcome,
)
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace, RetrievedChunk
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings
from finrag.generation.engine import ChainProtocol, FinRAGEngine, RetrieverProtocol
from finrag.generation.prompt import PROMPT_VERSION
from finrag.generation.providers import (
    GROQ_BASE_URL,
    FallbackChain,
    GeminiProvider,
    LLMProvider,
    OpenAICompatibleProvider,
    ProviderReply,
)
from finrag.retrieval.config import RetrievalSettings, configure_torch_determinism
from finrag.retrieval.embedder import Embedder
from finrag.retrieval.indexer import is_scope_variant_collection

logger = logging.getLogger(__name__)


class FinalReportRejectedError(ValueError):
    """Se lanza cuando un informe final incumple las reglas D4/P1-4 (p. ej. provider_error > 0)."""


class _BudgetExhaustedError(RuntimeError):
    """Señal interna cuando se alcanza ``--max-llm-calls`` antes de invocar al proveedor."""


@runtime_checkable
class EngineProtocol(Protocol):
    """Interfaz mínima de motor RAG consumida por el runner (``FinRAGEngine`` o doble)."""

    def answer(self, request: QueryRequest) -> FinRAGResponse: ...


@runtime_checkable
class JudgeRunnerProtocol(Protocol):
    """Interfaz mínima del juez RAGAS inyectable en tests."""

    def score_cases(self, targets: Sequence[Any], *, budget: Any | None = None) -> Any: ...


@dataclass
class CallBudget:
    """Contador de llamadas reales (no cacheadas) frente a ``--max-llm-calls``."""

    limit: int | None
    used: int = 0
    exhausted: bool = False

    def can_spend(self, calls: int = 1) -> bool:
        if self.limit is None:
            return True
        return self.used + calls <= self.limit

    def record_real_calls(self, calls: int = 1) -> None:
        self.used += calls

    def mark_exhausted(self) -> None:
        self.exhausted = True


class BudgetedProvider:
    """Envuelve un ``LLMProvider`` para contabilizar y limitar solo llamadas reales."""

    def __init__(self, inner: LLMProvider, budget: CallBudget) -> None:
        self._inner = inner
        self._budget = budget

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def model(self) -> str:
        return self._inner.model

    @property
    def schema_mode(self):  # type: ignore[no-untyped-def]
        return self._inner.schema_mode

    @property
    def has_key(self) -> bool:
        return self._inner.has_key

    @property
    def extra_body(self):  # type: ignore[no-untyped-def]
        return getattr(self._inner, "extra_body", None)

    def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: type[Any],
        schema_mode: Any,
    ) -> ProviderReply:
        if not self._budget.can_spend(1):
            self._budget.mark_exhausted()
            raise _BudgetExhaustedError("Presupuesto --max-llm-calls agotado.")
        self._budget.record_real_calls(1)
        return self._inner.complete(messages, schema, schema_mode)


class _SingleTraceRetriever:
    """Devuelve una traza ya calculada para evitar recuperar dos veces con ``mean_top2``."""

    def __init__(self, trace: RetrievalTrace) -> None:
        self._trace = trace

    def retrieve(
        self,
        query: str,
        filters: QueryFilters = QueryFilters(),  # noqa: B008
        mode: RetrievalMode = RetrievalMode.HYBRID_RERANK,
        tau: float | None = None,
    ) -> RetrievalTrace:
        return self._trace


@dataclass(frozen=True)
class EvalExecutionResult:
    """Resultado completo de la ejecución de evaluación, rutas y tabla Markdown."""

    report: EvalReport
    is_final: bool
    final_rejection_reasons: list[str] = field(default_factory=list)
    provider_error_count: int = 0
    budget_exhausted: bool = False
    judge_skipped_metrics: int = 0
    judge_skipped_details: list[str] = field(default_factory=list)
    gate_signal: GateSignal = GateSignal.MAX
    tau_source: str | None = None
    per_case_faithfulness: dict[str, float | None] = field(default_factory=dict)
    per_case_relevancy: dict[str, float | None] = field(default_factory=dict)
    json_path: Path | None = None
    markdown_path: Path | None = None
    markdown_table: str = ""


def compute_gate_signal(
    final: Sequence[RetrievedChunk],
    signal: GateSignal = GateSignal.MAX,
) -> float | None:
    """Calcula la señal del gate (``max`` o ``mean_top2``) sin alterar ``RetrievalTrace``."""
    scores = [c.rerank_score for c in final if c.rerank_score is not None]
    if not scores:
        return None
    if signal is GateSignal.MAX:
        return max(scores)
    top2 = sorted(scores, reverse=True)[:2]
    return sum(top2) / len(top2)


def build_groq_only_chain(
    gen_settings: GenerationSettings,
    *,
    cache_dir: Path,
    budget: CallBudget | None = None,
    prompt_version: str = PROMPT_VERSION,
) -> FallbackChain:
    """Construye ``FallbackChain`` fijada a Groq sin fallback y con caché activa (D4)."""
    groq_provider: LLMProvider = OpenAICompatibleProvider(
        name="groq",
        model=gen_settings.groq_model,
        base_url=GROQ_BASE_URL,
        api_key=gen_settings.groq_api_key,
        timeout_s=gen_settings.llm_timeout_s,
        max_output_tokens=gen_settings.llm_max_output_tokens,
        schema_mode=gen_settings.groq_schema_mode,
    )
    if budget is not None:
        groq_provider = BudgetedProvider(groq_provider, budget)
    return FallbackChain(
        [groq_provider],
        cache=LLMCache(cache_dir),
        prompt_version=prompt_version,
    )


def build_generator_chain(
    gen_settings: GenerationSettings,
    *,
    provider: str,
    cache_dir: Path,
    budget: CallBudget | None = None,
    prompt_version: str = PROMPT_VERSION,
) -> FallbackChain:
    """Cadena de un proveedor (``groq`` o ``gemini``), sin fallback y con caché (D1, Fase 6)."""
    if provider == "groq":
        return build_groq_only_chain(
            gen_settings, cache_dir=cache_dir, budget=budget, prompt_version=prompt_version
        )
    if provider != "gemini":
        raise ValueError(f"Generador no soportado: {provider!r} (groq o gemini).")
    gemini_provider: LLMProvider = GeminiProvider(
        model=gen_settings.llm_primary,
        api_key=gen_settings.gemini_api_key,
        timeout_s=gen_settings.llm_timeout_s,
        max_output_tokens=gen_settings.llm_max_output_tokens,
        schema_mode=gen_settings.gemini_schema_mode,
    )
    if budget is not None:
        gemini_provider = BudgetedProvider(gemini_provider, budget)
    return FallbackChain(
        [gemini_provider],
        cache=LLMCache(cache_dir),
        prompt_version=prompt_version,
    )


def _generator_model(config: EvalRunConfig, gen_settings: GenerationSettings) -> str:
    """Modelo del generador seleccionado, tal como se registra en el informe."""
    if config.generator_provider == "gemini":
        return gen_settings.llm_primary
    return gen_settings.groq_model


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _retrieval_latency_ms(trace: RetrievalTrace) -> float:
    lat = trace.latencies
    return float(lat.embed_ms + lat.search_ms + (lat.rerank_ms or 0.0))


def _resolve_git_sha() -> str | None:
    env_sha = os.environ.get("GIT_SHA", "").strip()
    if env_sha:
        return env_sha
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    sha = proc.stdout.strip()
    return sha or None


def _compute_dataset_version(dataset_path: Path, manifest_path: Path) -> str:
    if manifest_path.is_file():
        return dataset_version(dataset_path, manifest_path)
    digest = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    return f"{digest}no_manifest"


def _make_run_id(split: EvalSplit, mode: RetrievalMode, gate_signal: GateSignal) -> str:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    suffix = uuid.uuid4().hex[:6]
    return f"{split.value}_{mode.value}_{gate_signal.value}_{ts}_{suffix}"


def _build_confidence_intervals(
    *,
    answerable_pairs: Sequence[tuple[EvalCase, EvalCaseResult]],
    answered_pairs: Sequence[tuple[EvalCase, EvalCaseResult]],
    evaluated_cases: Sequence[EvalCase],
    per_case: Sequence[EvalCaseResult],
    faithfulness_vals: Sequence[float],
    relevancy_vals: Sequence[float],
    n: int,
    seed: int,
) -> dict[str, MetricCI]:
    cis: dict[str, MetricCI] = {}

    if answerable_pairs:
        recalls = [
            recall_at_k(res.retrieved_article_ids, case.gold_article_ids, k=5)
            for case, res in answerable_pairs
        ]
        mrrs = [
            mrr(res.retrieved_article_ids, case.gold_article_ids) for case, res in answerable_pairs
        ]
        ndcgs = [
            ndcg_at_k(res.retrieved_article_ids, case.gold_article_ids, k=5)
            for case, res in answerable_pairs
        ]
        cis["recall_at_5"] = bootstrap_ci(recalls, n=n, seed=seed)
        cis["mrr"] = bootstrap_ci(mrrs, n=n, seed=seed)
        cis["ndcg_at_5"] = bootstrap_ci(ndcgs, n=n, seed=seed)

        cit_recalls = [
            citation_precision_recall(res.cited_article_ids, case.gold_article_ids).recall
            if not res.abstained
            else 0.0
            for case, res in answerable_pairs
        ]
        cis["citation_recall"] = bootstrap_ci(cit_recalls, n=n, seed=seed)

    if answered_pairs:
        cit_precs = [
            citation_precision_recall(res.cited_article_ids, case.gold_article_ids).precision
            for case, res in answered_pairs
        ]
        cis["citation_precision"] = bootstrap_ci(cit_precs, n=n, seed=seed)

    if faithfulness_vals:
        cis["faithfulness"] = bootstrap_ci(faithfulness_vals, n=n, seed=seed)
    if relevancy_vals:
        cis["answer_relevancy"] = bootstrap_ci(relevancy_vals, n=n, seed=seed)

    # Codifica cada par (esperado, predicho) en {0, 1, 2, 3} para reutilizar bootstrap_ci.
    result_map = {r.case_id: r for r in per_case}
    encoded = [
        float(
            2 * int(case.expected_behavior is ExpectedBehavior.ABSTAIN)
            + int(result_map[case.case_id].abstained)
        )
        for case in evaluated_cases
    ]

    def _abstention_f1_stat(sample: Sequence[float]) -> float:
        tp = sum(1 for v in sample if v == 3.0)
        fp = sum(1 for v in sample if v == 1.0)
        fn = sum(1 for v in sample if v == 2.0)
        denom = 2 * tp + fp + fn
        return (2.0 * tp / denom) if denom > 0 else 0.0

    cis["abstention_f1"] = bootstrap_ci(encoded, stat=_abstention_f1_stat, n=n, seed=seed)

    latencies = [r.latency_ms for r in per_case]
    cis["latency_p50_ms"] = bootstrap_ci(
        latencies, lambda s: float(np.percentile(s, 50.0)), n=n, seed=seed
    )
    cis["latency_p95_ms"] = bootstrap_ci(
        latencies, lambda s: float(np.percentile(s, 95.0)), n=n, seed=seed
    )
    return cis


def _evaluate_retrieval_only_case(
    case: EvalCase,
    *,
    retriever: RetrieverProtocol,
    mode: RetrievalMode,
    tau: float | None,
    gate_signal: GateSignal,
) -> tuple[EvalCaseResult, RetrievalTrace]:
    trace = retriever.retrieve(case.question, filters=QueryFilters(), mode=mode, tau=tau)
    retrieved_ids = [chunk.chunk.article_id for chunk in trace.final]
    if mode is RetrievalMode.HYBRID_RERANK:
        assert tau is not None
        signal_score = compute_gate_signal(trace.final, gate_signal)
        gate_passed = signal_score is not None and signal_score >= tau
    else:
        gate_passed = trace.gate_passed

    abstained = not gate_passed
    reason = AbstentionReason.LOW_RETRIEVAL_SCORE if abstained else None
    expected_abstain = case.expected_behavior is ExpectedBehavior.ABSTAIN
    return (
        EvalCaseResult(
            case_id=case.case_id,
            category=case.category,
            retrieved_article_ids=retrieved_ids,
            abstained=abstained,
            abstention_reason=reason,
            correct_behavior=(abstained == expected_abstain),
            cited_article_ids=[],
            max_rerank_score=trace.max_rerank_score,
            latency_ms=_retrieval_latency_ms(trace),
        ),
        trace,
    )


def _response_to_case_result(
    case: EvalCase,
    response: FinRAGResponse,
    *,
    override_low_score: bool = False,
) -> EvalCaseResult:
    trace = response.retrieval_trace
    retrieved_ids = [chunk.chunk.article_id for chunk in trace.final]

    if override_low_score:
        abstained = True
        reason: AbstentionReason | None = AbstentionReason.LOW_RETRIEVAL_SCORE
        cited_ids: list[str] = []
    else:
        abstained = response.status is AnswerStatus.ABSTAINED
        reason = response.abstention_reason
        if abstained:
            cited_ids = []
        else:
            by_cid = trace.by_citation_id()
            cited_ids = _dedupe_preserve_order(
                [by_cid[cit.citation_id].chunk.article_id for cit in response.citations]
            )

    expected_abstain = case.expected_behavior is ExpectedBehavior.ABSTAIN
    return EvalCaseResult(
        case_id=case.case_id,
        category=case.category,
        retrieved_article_ids=retrieved_ids,
        abstained=abstained,
        abstention_reason=reason,
        correct_behavior=(abstained == expected_abstain),
        cited_article_ids=cited_ids,
        max_rerank_score=trace.max_rerank_score,
        latency_ms=float(response.latency_ms),
    )


def _is_deterministic_provider_failure(response: FinRAGResponse) -> bool:
    """Devuelve True si el ``provider_error`` procede solo de fallos deterministas."""
    if (
        response.status is not AnswerStatus.ABSTAINED
        or response.abstention_reason is not AbstentionReason.PROVIDER_ERROR
        or response.generation is None
        or not response.generation.attempts
    ):
        return False
    return all(
        attempt.outcome in (ProviderOutcome.INVALID_JSON, ProviderOutcome.NON_RETRYABLE_ERROR)
        for attempt in response.generation.attempts
    )


def _count_real_attempts(response: FinRAGResponse) -> int:
    if response.generation is None:
        return 0
    return sum(
        1
        for attempt in response.generation.attempts
        if attempt.outcome.value not in ("cache_hit", "skipped_no_key")
    )


def format_report_markdown(result: EvalExecutionResult) -> str:
    """Genera una tabla Markdown legible del informe y el detalle por caso (D10)."""
    report = result.report
    cis = report.confidence_intervals

    def _fmt_metric(val: float | None, key: str, *, fmt: str = ".4f") -> str:
        if val is None:
            return "—"
        ci = cis.get(key)
        if ci is None:
            return f"{val:{fmt}}"
        return f"{val:{fmt}} [{ci.low:{fmt}}, {ci.high:{fmt}}]"

    status_label = "FINAL" if result.is_final else "NO FINAL"
    reasons = ", ".join(result.final_rejection_reasons) if result.final_rejection_reasons else "—"
    tau_str = (
        f"{report.tau:.4f} ({result.tau_source or 'config'})" if report.tau is not None else "N/A"
    )
    gen_str = (
        f"{report.generator_provider}/{report.llm_model}"
        if report.generator_provider and report.llm_model
        else "—"
    )
    judge_str = (
        f"{report.judge_provider}/{report.judge_llm_model}"
        if report.judge_provider and report.judge_llm_model
        else "—"
    )
    skipped_str = (
        f"{result.judge_skipped_metrics} ({', '.join(result.judge_skipped_details)})"
        if result.judge_skipped_details
        else str(result.judge_skipped_metrics)
    )
    det_str = (
        ", ".join(report.deterministic_generation_failures)
        if report.deterministic_generation_failures
        else "—"
    )

    lines: list[str] = [
        f"# Informe de evaluación FinRAG — `{report.run_id}` ({status_label})",
        "",
        "| Campo | Valor |",
        "| :--- | :--- |",
        f"| Estado | **{status_label}** ({reasons}) |",
        f"| Split / Modo | `{report.split.value}` / `{report.mode.value}` |",
        f"| Señal gate / tau | `{result.gate_signal.value}` / `{tau_str}` |",
        (
            f"| Embeddings / Reranker | `{report.embedding_model}` / "
            f"`{report.reranker_model or '—'}` |"
        ),
        f"| Generador / Juez | `{gen_str}` / `{judge_str}` |",
        f"| Casos / provider_error | `{report.n_cases}` / `{result.provider_error_count}` |",
        f"| deterministic_generation_failures | `{det_str}` |",
        f"| ragas_skipped | `{skipped_str}` |",
        f"| dataset_version | `{report.dataset_version}` |",
        f"| git_sha | `{report.git_sha or '—'}` |",
        "",
        "## Métricas agregadas (con IC95 bootstrap)",
        "",
        "| Métrica | Valor [IC95] |",
        "| :--- | :---: |",
        f"| Recall@5 | {_fmt_metric(report.retrieval.recall_at_5, 'recall_at_5')} |",
        f"| MRR | {_fmt_metric(report.retrieval.mrr, 'mrr')} |",
        f"| NDCG@5 | {_fmt_metric(report.retrieval.ndcg_at_5, 'ndcg_at_5')} |",
    ]

    if report.generation is not None:
        gen = report.generation
        lines.extend(
            [
                f"| Faithfulness (RAGAS) | {_fmt_metric(gen.faithfulness, 'faithfulness')} |",
                (
                    "| Answer Relevancy (RAGAS) | "
                    f"{_fmt_metric(gen.answer_relevancy, 'answer_relevancy')} |"
                ),
                (
                    "| Citation Precision | "
                    f"{_fmt_metric(gen.citation_precision, 'citation_precision')} |"
                ),
                f"| Citation Recall | {_fmt_metric(gen.citation_recall, 'citation_recall')} |",
            ]
        )

    if report.abstention is not None:
        lines.extend(
            [
                f"| Abstention Precision | {report.abstention.precision:.4f} |",
                f"| Abstention Recall | {report.abstention.recall:.4f} |",
                f"| Abstention F1 | {_fmt_metric(report.abstention.f1, 'abstention_f1')} |",
            ]
        )

    p50_str = _fmt_metric(report.latency.p50_ms, "latency_p50_ms", fmt=".1f")
    p95_str = _fmt_metric(report.latency.p95_ms, "latency_p95_ms", fmt=".1f")
    lines.extend(
        [
            f"| Latencia P50 (ms) | {p50_str} |",
            f"| Latencia P95 (ms) | {p95_str} |",
            "",
            "## Resultados por caso",
            "",
            (
                "| Case | Categoría | Abstención | Motivo | Correcto | "
                "Rerank máx. | Faith. | Relev. | Latencia (ms) |"
            ),
            "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )

    for res in report.per_case:
        f_val = result.per_case_faithfulness.get(res.case_id)
        r_val = result.per_case_relevancy.get(res.case_id)
        rerank_str = f"{res.max_rerank_score:.4f}" if res.max_rerank_score is not None else "—"
        f_str = f"{f_val:.3f}" if f_val is not None else "—"
        r_str = f"{r_val:.3f}" if r_val is not None else "—"
        reason_str = res.abstention_reason.value if res.abstention_reason is not None else "—"
        lines.append(
            f"| {res.case_id} | {res.category.value} | {'sí' if res.abstained else 'no'} | "
            f"{reason_str} | {'sí' if res.correct_behavior else 'no'} | "
            f"{rerank_str} | {f_str} | {r_str} | {res.latency_ms:.1f} |"
        )

    return "\n".join(lines) + "\n"


def _resolve_output_dir(out_dir: Path, *, is_final: bool) -> Path:
    resolved_default = DEFAULT_REPORTS_DIR.resolve()
    if out_dir.resolve() == resolved_default and not is_final:
        return out_dir / INTERMEDIATE_REPORTS_SUBDIR
    return out_dir


def _save_outputs(result: EvalExecutionResult, *, out_dir: Path) -> EvalExecutionResult:
    target_dir = _resolve_output_dir(out_dir, is_final=result.is_final)
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / f"{result.report.run_id}.json"
    md_path = target_dir / f"{result.report.run_id}.md"

    md_text = format_report_markdown(result)
    json_path.write_text(result.report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    md_path.write_text(md_text, encoding="utf-8")

    return EvalExecutionResult(
        report=result.report,
        is_final=result.is_final,
        final_rejection_reasons=result.final_rejection_reasons,
        provider_error_count=result.provider_error_count,
        budget_exhausted=result.budget_exhausted,
        judge_skipped_metrics=result.judge_skipped_metrics,
        judge_skipped_details=result.judge_skipped_details,
        gate_signal=result.gate_signal,
        tau_source=result.tau_source,
        per_case_faithfulness=result.per_case_faithfulness,
        per_case_relevancy=result.per_case_relevancy,
        json_path=json_path,
        markdown_path=md_path,
        markdown_table=md_text,
    )


def run_evaluation(
    config: EvalRunConfig,
    *,
    cases: Sequence[EvalCase] | None = None,
    retriever: RetrieverProtocol | None = None,
    chain: ChainProtocol | None = None,
    engine: EngineProtocol | None = None,
    judge: JudgeRunnerProtocol | None = None,
    embedder: Embedder | None = None,
    embedding_model_name: str | None = None,
    reranker_model_name: str | None = None,
    ret_settings: RetrievalSettings | None = None,
    gen_settings: GenerationSettings | None = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> EvalExecutionResult:
    """Ejecuta una evaluación completa (nivel A o B) y genera ``EvalReport`` + Markdown."""
    if config.retrieval_only and engine is not None:
        raise ValueError("--retrieval-only no admite un motor de generación.")

    active_ret_settings = ret_settings or RetrievalSettings()
    configure_torch_determinism(active_ret_settings.torch_threads)
    if config.reranker_model is not None:
        active_ret_settings = active_ret_settings.model_copy(
            update={"reranker_model": config.reranker_model}
        )
    if config.reranker_backend is not None:
        active_ret_settings = active_ret_settings.model_copy(
            update={"reranker_backend": config.reranker_backend}
        )
    if config.top_k_candidates is not None:
        active_ret_settings = active_ret_settings.model_copy(
            update={"top_k_candidates": config.top_k_candidates}
        )
    if config.collection is not None:
        col_updates: dict[str, object] = {"qdrant_collection_alias": config.collection}
        if is_scope_variant_collection(config.collection):
            col_updates["index_scope_variant"] = True
        active_ret_settings = active_ret_settings.model_copy(update=col_updates)

    active_gen_settings = gen_settings or GenerationSettings()
    resolved_reranker_model: str | None = None
    resolved_reranker_backend: str | None = None
    if config.mode is RetrievalMode.HYBRID_RERANK:
        resolved_reranker_model = reranker_model_name or active_ret_settings.reranker_model
        resolved_reranker_backend = active_ret_settings.reranker_backend

    tau, tau_source = resolve_tau(
        mode=config.mode,
        explicit_tau=config.tau,
        tau_file=config.tau_file,
        retrieval_settings=active_ret_settings,
        reranker_model=resolved_reranker_model,
        reranker_backend=resolved_reranker_backend,
    )

    if cases is None:
        validate_dist = config.validate_distribution
        if validate_dist is None:
            try:
                validate_dist = config.dataset_path.resolve().is_relative_to(
                    Path("eval/datasets").resolve()
                )
            except OSError:
                validate_dist = False
        all_cases = load_dataset(config.dataset_path, validate_distribution=validate_dist)
        is_full_golden = len(all_cases) == 80
    else:
        all_cases = list(cases)
        is_full_golden = len(all_cases) == 80

    split_cases = [c for c in all_cases if c.split is config.split]
    if not split_cases:
        raise ValueError(f"no hay casos para el split '{config.split.value}'")

    dset_ver = (
        _compute_dataset_version(config.dataset_path, manifest_path)
        if config.dataset_path.is_file()
        else "in-memory"
    )
    resolved_embedding_model = embedding_model_name or active_ret_settings.embedding_model

    budget = CallBudget(limit=config.max_llm_calls)

    # Construcción perezosa de dependencias reales solo cuando no se inyectan dobles.
    active_retriever = retriever
    active_embedder = embedder
    if active_retriever is None and engine is None:
        active_retriever, active_embedder = _build_real_retriever(
            active_ret_settings, mode=config.mode
        )

    resolved_judge: JudgeProvider | None = None
    judge_note = "desactivado"
    if not config.retrieval_only:
        resolved_judge, judge_note = resolve_judge_provider(
            requested_judge=config.judge_provider,
            generator_provider=config.generator_provider,
            retrieval_only=config.retrieval_only,
            no_judge=config.no_judge,
            gemini_available=(active_gen_settings.gemini_api_key is not None or judge is not None),
            openrouter_available=(
                active_gen_settings.openrouter_api_key is not None or judge is not None
            ),
            groq_available=(active_gen_settings.groq_api_key is not None or judge is not None),
            anthropic_available=(
                EvalJudgeSettings().anthropic_api_key is not None or judge is not None
            ),
            allow_switch_on_collision=True,
        )
        if "omitidas" in judge_note or "cambiado" in judge_note:
            logger.warning("Política juez != generador: %s", judge_note)
        if (
            resolved_judge is JudgeProvider.GROQ
            and config.generator_provider.strip().casefold() == "groq"
        ):
            from eval.ragas_adapter import resolve_judge_model

            judge_model_name = resolve_judge_model(resolved_judge, active_gen_settings)
            if (
                judge_model_name.strip().casefold()
                == active_gen_settings.groq_model.strip().casefold()
            ):
                raise ValueError(
                    f"El modelo del juez ({judge_model_name}) no puede coincidir con el "
                    f"modelo del generador ({active_gen_settings.groq_model}) (ADR-003)."
                )

    active_chain = chain
    active_engine = engine
    if not config.retrieval_only and active_engine is None:
        if active_chain is None:
            active_chain = build_generator_chain(
                active_gen_settings,
                provider=config.generator_provider,
                cache_dir=config.llm_cache_dir,
                budget=budget,
            )
        active_engine = FinRAGEngine(active_retriever, active_chain, tau=tau)  # type: ignore[arg-type]

    evaluated_cases: list[EvalCase] = []
    per_case: list[EvalCaseResult] = []
    answered_responses: list[tuple[EvalCase, FinRAGResponse]] = []
    deterministic_failures: list[str] = []

    for idx, case in enumerate(split_cases):
        if idx > 0 and config.min_interval_s > 0:
            sleep_fn(config.min_interval_s)

        if config.retrieval_only:
            assert active_retriever is not None
            case_res, _ = _evaluate_retrieval_only_case(
                case,
                retriever=active_retriever,
                mode=config.mode,
                tau=tau,
                gate_signal=config.gate_signal,
            )
            evaluated_cases.append(case)
            per_case.append(case_res)
            continue

        # Nivel B: con motor o retriever+chain
        if (
            config.gate_signal is GateSignal.MEAN_TOP2
            and config.mode is RetrievalMode.HYBRID_RERANK
            and active_retriever is not None
        ):
            assert tau is not None
            trace = active_retriever.retrieve(
                case.question, filters=QueryFilters(), mode=config.mode, tau=tau
            )
            signal_score = compute_gate_signal(trace.final, GateSignal.MEAN_TOP2)
            if signal_score is None or signal_score < tau:
                evaluated_cases.append(case)
                per_case.append(
                    EvalCaseResult(
                        case_id=case.case_id,
                        category=case.category,
                        retrieved_article_ids=[c.chunk.article_id for c in trace.final],
                        abstained=True,
                        abstention_reason=AbstentionReason.LOW_RETRIEVAL_SCORE,
                        correct_behavior=(case.expected_behavior is ExpectedBehavior.ABSTAIN),
                        cited_article_ids=[],
                        max_rerank_score=trace.max_rerank_score,
                        latency_ms=_retrieval_latency_ms(trace),
                    )
                )
                continue

            if active_chain is not None:
                local_engine: EngineProtocol = FinRAGEngine(
                    _SingleTraceRetriever(trace), active_chain, tau=tau
                )
                response = local_engine.answer(QueryRequest(query=case.question, mode=config.mode))
                # Suma la latencia de recuperación real al total del motor pre-cargado.
                total_ms = float(response.latency_ms) + _retrieval_latency_ms(trace)
                response = response.model_copy(update={"latency_ms": total_ms})
            else:
                assert active_engine is not None
                response = active_engine.answer(QueryRequest(query=case.question, mode=config.mode))
        else:
            assert active_engine is not None
            # Si se inyecta un doble externo sin BudgetedProvider, controla el presupuesto aquí.
            if (chain is not None or engine is not None) and not budget.can_spend(1):
                budget.mark_exhausted()
                break
            response = active_engine.answer(QueryRequest(query=case.question, mode=config.mode))

        if budget.exhausted:
            break

        # Si el engine era un doble externo (sin BudgetedProvider), contamos los intentos reales.
        if chain is not None or engine is not None:
            real_calls = _count_real_attempts(response)
            if real_calls > 0:
                budget.record_real_calls(real_calls)

        override_low = False
        if (
            config.gate_signal is GateSignal.MEAN_TOP2
            and config.mode is RetrievalMode.HYBRID_RERANK
            and active_retriever is None
            and response.status is AnswerStatus.ANSWERED
            and tau is not None
        ):
            signal_score = compute_gate_signal(response.retrieval_trace.final, GateSignal.MEAN_TOP2)
            if signal_score is None or signal_score < tau:
                override_low = True

        case_res = _response_to_case_result(case, response, override_low_score=override_low)
        evaluated_cases.append(case)
        per_case.append(case_res)
        if _is_deterministic_provider_failure(response):
            deterministic_failures.append(case.case_id)
        if not case_res.abstained:
            answered_responses.append((case, response))

    if not per_case:
        raise ValueError(
            "No se evaluó ningún caso (posible presupuesto --max-llm-calls=0 "
            "antes del primer caso)."
        )

    pairs = list(zip(evaluated_cases, per_case, strict=True))
    answerable_pairs = [
        (case, res) for case, res in pairs if case.expected_behavior is ExpectedBehavior.ANSWER
    ]
    answered_pairs = [(case, res) for case, res in pairs if not res.abstained]

    recalls = [
        recall_at_k(res.retrieved_article_ids, case.gold_article_ids, k=5)
        for case, res in answerable_pairs
    ]
    mrrs = [mrr(res.retrieved_article_ids, case.gold_article_ids) for case, res in answerable_pairs]
    ndcgs = [
        ndcg_at_k(res.retrieved_article_ids, case.gold_article_ids, k=5)
        for case, res in answerable_pairs
    ]

    retrieval_metrics = RetrievalMetrics(
        recall_at_5=(sum(recalls) / len(recalls)) if recalls else 0.0,
        mrr=(sum(mrrs) / len(mrrs)) if mrrs else 0.0,
        ndcg_at_5=(sum(ndcgs) / len(ndcgs)) if ndcgs else 0.0,
    )

    abstention_summary = abstention_prf(evaluated_cases, per_case)
    abstention_metrics: AbstentionMetrics = abstention_summary.metrics
    latency_metrics: LatencyMetrics = latency_percentiles([r.latency_ms for r in per_case])

    per_case_faith: dict[str, float | None] = {}
    per_case_rel: dict[str, float | None] = {}
    judge_skipped = 0
    judge_skipped_details: list[str] = []
    resolved_judge_model: str | None = None
    generation_metrics: GenerationMetrics | None = None

    if not config.retrieval_only:
        cit_precs = [
            citation_precision_recall(res.cited_article_ids, case.gold_article_ids).precision
            for case, res in answered_pairs
        ]
        cit_recs = [
            citation_precision_recall(res.cited_article_ids, case.gold_article_ids).recall
            if not res.abstained
            else 0.0
            for case, res in answerable_pairs
        ]

        if resolved_judge is not None:
            from eval.ragas_adapter import (
                JudgeTarget,
                RagasJudge,
                resolve_judge_model,
            )

            resolved_judge_model = resolve_judge_model(resolved_judge, active_gen_settings)
            if answered_responses:
                active_judge: JudgeRunnerProtocol
                if judge is not None:
                    active_judge = judge
                else:
                    if active_embedder is None:
                        from finrag.retrieval.embedder import BgeM3Embedder

                        active_embedder = BgeM3Embedder(
                            model_name=active_ret_settings.embedding_model,
                            device=active_ret_settings.embed_device,
                            use_fp16=active_ret_settings.use_fp16,
                            batch_size=active_ret_settings.embed_batch_size,
                        )
                    active_judge = RagasJudge.from_settings(
                        judge_provider=resolved_judge,
                        gen_settings=active_gen_settings,
                        embedder=active_embedder,
                        judge_cache_dir=config.judge_cache_dir,
                        embed_cache_dir=config.embed_cache_dir,
                        strictness=config.ragas_strictness,
                        max_retries=config.judge_max_retries,
                        backoff_base_s=config.judge_backoff_base_s,
                        timeout_s=config.judge_timeout_s,
                        budget=budget,
                    )

                targets = [
                    JudgeTarget(
                        case_id=case.case_id,
                        question=case.question,
                        answer=resp.answer,
                        contexts=[
                            f"{chunk.chunk.citation_label}\n{chunk.chunk.text}"
                            for chunk in resp.retrieval_trace.final
                        ],
                    )
                    for case, resp in answered_responses
                ]
                judge_outcome = active_judge.score_cases(targets, budget=budget)
                per_case_faith = dict(judge_outcome.faithfulness)
                per_case_rel = dict(judge_outcome.answer_relevancy)
                judge_skipped = int(judge_outcome.skipped_metrics)
                judge_skipped_details = list(judge_outcome.errors)

        faith_vals = [v for v in per_case_faith.values() if v is not None]
        rel_vals = [v for v in per_case_rel.values() if v is not None]

        # El contrato EvalReport exige judge_provider y judge_llm_model si hay métricas RAGAS.
        report_judge_provider = (
            resolved_judge.value
            if resolved_judge is not None and (faith_vals or rel_vals)
            else None
        )
        report_judge_model = resolved_judge_model if report_judge_provider is not None else None

        generation_metrics = GenerationMetrics(
            faithfulness=(sum(faith_vals) / len(faith_vals)) if faith_vals else None,
            answer_relevancy=(sum(rel_vals) / len(rel_vals)) if rel_vals else None,
            citation_precision=(sum(cit_precs) / len(cit_precs)) if cit_precs else 0.0,
            citation_recall=(sum(cit_recs) / len(cit_recs)) if cit_recs else 0.0,
        )
    else:
        faith_vals = []
        rel_vals = []
        report_judge_provider = None
        report_judge_model = None

    confidence_intervals = _build_confidence_intervals(
        answerable_pairs=answerable_pairs,
        answered_pairs=answered_pairs,
        evaluated_cases=evaluated_cases,
        per_case=per_case,
        faithfulness_vals=faith_vals,
        relevancy_vals=rel_vals,
        n=config.bootstrap_n,
        seed=config.bootstrap_seed,
    )

    report = EvalReport(
        run_id=_make_run_id(config.split, config.mode, config.gate_signal),
        created_at=datetime.now(UTC),
        git_sha=_resolve_git_sha(),
        dataset_version=dset_ver,
        split=config.split,
        mode=config.mode,
        tau=tau,
        embedding_model=resolved_embedding_model,
        reranker_model=resolved_reranker_model,
        llm_model=None if config.retrieval_only else _generator_model(config, active_gen_settings),
        generator_provider=None if config.retrieval_only else config.generator_provider,
        judge_provider=report_judge_provider,
        judge_llm_model=report_judge_model,
        n_cases=len(per_case),
        retrieval=retrieval_metrics,
        generation=generation_metrics,
        abstention=abstention_metrics,
        latency=latency_metrics,
        confidence_intervals=confidence_intervals,
        deterministic_generation_failures=deterministic_failures,
        per_case=per_case,
    )

    provider_error_count = sum(
        1 for res in per_case if res.abstention_reason is AbstentionReason.PROVIDER_ERROR
    )
    transient_provider_error_count = provider_error_count - len(deterministic_failures)
    rejection_reasons: list[str] = []
    if budget.exhausted:
        rejection_reasons.append("--max-llm-calls agotado")
    if transient_provider_error_count > 0:
        rejection_reasons.append(f"provider_error={transient_provider_error_count} (> 0, D4/P1-4)")
    if not is_full_golden:
        rejection_reasons.append(f"dataset parcial ({len(all_cases)} casos)")

    is_final = (
        not budget.exhausted
        and transient_provider_error_count == 0
        and len(per_case) == len(split_cases)
        and is_full_golden
    )

    result = EvalExecutionResult(
        report=report,
        is_final=is_final,
        final_rejection_reasons=rejection_reasons,
        provider_error_count=provider_error_count,
        budget_exhausted=budget.exhausted,
        judge_skipped_metrics=judge_skipped,
        judge_skipped_details=judge_skipped_details,
        gate_signal=config.gate_signal,
        tau_source=tau_source,
        per_case_faithfulness=per_case_faith,
        per_case_relevancy=per_case_rel,
    )
    saved = _save_outputs(result, out_dir=config.out_dir)

    if config.require_final and transient_provider_error_count > 0 and not budget.exhausted:
        raise FinalReportRejectedError(
            f"Informe final rechazado (NO FINAL): hay {transient_provider_error_count} caso(s) "
            "con provider_error transitorio > 0 (D4 / P1-4). Se guardó el informe intermedio en "
            f"{saved.json_path}; vuelve a ejecutar para reanudar desde la caché."
        )

    return saved


def _build_real_retriever(
    settings: RetrievalSettings,
    *,
    mode: RetrievalMode,
) -> tuple[RetrieverProtocol, Embedder]:
    from qdrant_client import QdrantClient

    from finrag.retrieval.embedder import BgeM3Embedder
    from finrag.retrieval.pipeline import Retriever
    from finrag.retrieval.reranker import build_reranker
    from finrag.retrieval.search import HybridSearcher

    client = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        timeout=settings.qdrant_timeout_s,
    )
    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    reranker = build_reranker(settings) if mode is RetrievalMode.HYBRID_RERANK else None
    searcher = HybridSearcher(client, embedder, settings)
    return Retriever(searcher, reranker, settings), embedder


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de la CLI ``python -m eval.run``."""
    parser = argparse.ArgumentParser(
        prog="eval.run",
        description="Runner de evaluación reproducible y ablation study de FinRAG (T4.4).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help=f"Ruta al dataset JSONL (por defecto: {DEFAULT_DATASET_PATH}).",
    )
    parser.add_argument(
        "--split",
        required=True,
        choices=[s.value for s in EvalSplit],
        help="Subconjunto a evaluar: calibration o test.",
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=[m.value for m in RetrievalMode],
        help="Configuración del ablation: dense, hybrid o hybrid_rerank.",
    )
    parser.add_argument(
        "--reranker-model",
        default=None,
        help="Sobrescribe RERANKER_MODEL en modo hybrid_rerank.",
    )
    parser.add_argument(
        "--reranker-backend",
        choices=["flag", "transformers", "onnx-int8"],
        default=None,
        help="Sobrescribe RERANKER_BACKEND en modo hybrid_rerank.",
    )
    parser.add_argument(
        "--top-k-candidates",
        type=int,
        default=None,
        help="Sobrescribe top_k_candidates de etapa 1.",
    )
    parser.add_argument(
        "--collection",
        default=None,
        help="Nombre de colección o alias Qdrant sobre el que evaluar (sin mover el alias).",
    )
    parser.add_argument(
        "--gate-signal",
        choices=[g.value for g in GateSignal],
        default=GateSignal.MAX.value,
        help="Señal del gate de capa 1 sobre final: max (defecto) o mean_top2.",
    )
    parser.add_argument(
        "--tau-file",
        type=Path,
        default=None,
        help="Ruta al JSON con el umbral tau calibrado.",
    )
    parser.add_argument(
        "--tau",
        type=float,
        default=None,
        help="Umbral tau explícito en [0, 1] (prioridad sobre --tau-file).",
    )
    parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="Nivel A: evalúa solo recuperación, capa 1 y latencia sin LLM ni RAGAS.",
    )
    parser.add_argument(
        "--generator",
        choices=["groq", "gemini"],
        default="groq",
        help="Generador LLM único, sin fallback: groq (defecto, Fase 4) o gemini (D1, Fase 6).",
    )
    parser.add_argument(
        "--judge",
        choices=[j.value for j in JudgeProvider],
        default=JudgeProvider.GEMINI.value,
        help="Juez RAGAS único por ejecución: anthropic, groq, gemini (defecto) u openrouter.",
    )
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Desactiva las métricas RAGAS (mantiene generación y citas).",
    )
    parser.add_argument(
        "--max-llm-calls",
        type=int,
        default=None,
        help="Tope máximo de llamadas reales (no cacheadas) a LLM.",
    )
    parser.add_argument(
        "--min-interval-s",
        type=float,
        default=0.0,
        help="Pausa mínima en segundos entre casos (útil para respetar TPM gratuito).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Directorio de salida para .json y .md (por defecto: {DEFAULT_REPORTS_DIR}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de ``python -m eval.run``."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    config = EvalRunConfig(
        dataset_path=args.dataset,
        split=EvalSplit(args.split),
        mode=RetrievalMode(args.mode),
        reranker_model=args.reranker_model,
        reranker_backend=args.reranker_backend,
        top_k_candidates=args.top_k_candidates,
        collection=args.collection,
        gate_signal=GateSignal(args.gate_signal),
        tau_file=args.tau_file,
        tau=args.tau,
        retrieval_only=args.retrieval_only,
        judge_provider=JudgeProvider(args.judge),
        generator_provider=args.generator,
        no_judge=args.no_judge,
        max_llm_calls=args.max_llm_calls,
        min_interval_s=args.min_interval_s,
        out_dir=args.out,
    )

    try:
        result = run_evaluation(config)
    except FinalReportRejectedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(result.markdown_table)
    print(f"JSON guardado en: {result.json_path}")
    print(f"Tabla Markdown guardada en: {result.markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
