"""Diagnóstico de proveedores OpenRouter con fragmentos reales sin exponer contenido ni claves.

Uso típico dentro del contenedor ``ml``:
    docker compose run --rm ml uv run python backend/scripts/diagnose_provider.py
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import openai
import yaml
from pydantic import ValidationError
from qdrant_client import QdrantClient

from finrag.contracts.generation import LLMStructuredAnswer
from finrag.contracts.retrieval import RetrievalMode
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.prompt import build_messages
from finrag.generation.providers import OPENROUTER_BASE_URL, OpenAICompatibleProvider
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import build_reranker
from finrag.retrieval.search import HybridSearcher

_SMOKE_YAML = Path("backend/tests/retrieval/smoke_queries.yaml")
_DEFAULT_SMOKE_IDS = ("smoke-1", "smoke-2", "smoke-3")
_DEFAULT_CANDIDATES = (
    "baidu/ernie-5.5-flash-preview:free",
    "liquid/lfm-3-1.7b:free",
    "recursive/flint-v1.0:free",
)
_DEFAULT_MODES = (SchemaMode.JSON_SCHEMA_STRIPPED, SchemaMode.JSON_OBJECT)


@dataclass(frozen=True, slots=True)
class DiagnosticResult:
    """Resumen seguro de una llamada de diagnóstico (sin texto libre ni secretos)."""

    model: str
    schema_mode: SchemaMode
    query_id: str
    valid: bool
    latency_ms: float
    finish_reason: str | None
    prefix_kind: str
    content_len: int
    pydantic_errors: tuple[tuple[str, str], ...]
    error_label: str | None = None
    answer_status: str | None = None


def classify_prefix(content: str | None) -> str:
    """Clasifica cómo empieza la respuesta sin exponer su contenido."""
    if content is None or content == "":
        return "empty"
    stripped = content.lstrip()
    if stripped.startswith("```"):
        return "markdown_fence"
    if stripped.startswith("{"):
        return "json_object"
    if stripped.startswith("["):
        return "json_array"
    return "text"


def extract_pydantic_errors(exc: ValidationError, *, limit: int = 5) -> tuple[tuple[str, str], ...]:
    """Extrae pares ``(loc, type)`` de un ``ValidationError`` sin incluir valores."""
    items: list[tuple[str, str]] = []
    for err in exc.errors()[:limit]:
        loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
        err_type = str(err.get("type", "validation_error"))
        items.append((loc, err_type))
    return tuple(items)


def load_smoke_queries(
    smoke_ids: tuple[str, ...],
    *,
    path: Path = _SMOKE_YAML,
) -> list[tuple[str, str]]:
    """Carga los pares ``(id, query)`` seleccionados de ``smoke_queries.yaml``."""
    with path.open("r", encoding="utf-8") as fh:
        raw: list[dict[str, Any]] = yaml.safe_load(fh)
    by_id = {str(item["id"]): str(item["query"]) for item in raw}
    selected: list[tuple[str, str]] = []
    for qid in smoke_ids:
        if qid not in by_id:
            raise KeyError(f"Consulta smoke no encontrada: {qid}")
        selected.append((qid, by_id[qid]))
    return selected


def build_real_messages(
    queries: list[tuple[str, str]],
) -> list[tuple[str, list[dict[str, str]]]]:
    """Ejecuta retrieval real una sola vez por pregunta y construye los mensajes LLM."""
    ret_settings = RetrievalSettings()
    client = QdrantClient(
        url=ret_settings.qdrant_url,
        api_key=ret_settings.qdrant_api_key,
        timeout=ret_settings.qdrant_timeout_s,
    )
    embedder = BgeM3Embedder(
        model_name=ret_settings.embedding_model,
        device=ret_settings.embed_device,
        use_fp16=ret_settings.use_fp16,
        batch_size=ret_settings.embed_batch_size,
    )
    reranker = build_reranker(ret_settings)
    searcher = HybridSearcher(client, embedder, ret_settings)
    retriever = Retriever(searcher, reranker, ret_settings)

    prepared: list[tuple[str, list[dict[str, str]]]] = []
    for qid, query_text in queries:
        trace = retriever.retrieve(
            query_text,
            mode=RetrievalMode.HYBRID_RERANK,
            tau=0.0,
        )
        prepared.append((qid, build_messages(query_text, trace.final)))
    return prepared


def probe_openrouter_once(
    client: openai.OpenAI,
    *,
    model: str,
    schema_mode: SchemaMode,
    query_id: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    disable_reasoning: bool = False,
) -> DiagnosticResult:
    """Realiza una única llamada a OpenRouter y devuelve métricas diagnósticas seguras."""
    response_format = OpenAICompatibleProvider._build_response_format(
        LLMStructuredAnswer, schema_mode
    )
    extra_body: dict[str, Any] | None = (
        {"reasoning": {"enabled": False}} if disable_reasoning else None
    )
    t0 = time.perf_counter()
    try:
        completion = client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.0,
            max_tokens=max_tokens,
            response_format=response_format,  # type: ignore[arg-type]
            extra_body=extra_body,
        )
    except openai.APITimeoutError:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            finish_reason=None,
            prefix_kind="none",
            content_len=0,
            pydantic_errors=(),
            error_label="timeout",
        )
    except openai.RateLimitError:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            finish_reason=None,
            prefix_kind="none",
            content_len=0,
            pydantic_errors=(),
            error_label="http_429",
        )
    except openai.APIStatusError as exc:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            finish_reason=None,
            prefix_kind="none",
            content_len=0,
            pydantic_errors=(),
            error_label=f"http_{exc.status_code}",
        )
    except openai.OpenAIError as exc:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            finish_reason=None,
            prefix_kind="none",
            content_len=0,
            pydantic_errors=(),
            error_label=type(exc).__name__,
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if not completion.choices:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=elapsed_ms,
            finish_reason="no_choices",
            prefix_kind="empty",
            content_len=0,
            pydantic_errors=(),
            error_label="empty_choices",
        )

    choice = completion.choices[0]
    finish_reason = choice.finish_reason
    content = choice.message.content
    prefix_kind = classify_prefix(content)
    content_len = len(content) if content is not None else 0

    if content is None or content == "":
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=elapsed_ms,
            finish_reason=finish_reason,
            prefix_kind=prefix_kind,
            content_len=content_len,
            pydantic_errors=(),
            error_label="empty_content",
        )

    try:
        parsed = LLMStructuredAnswer.model_validate_json(content)
    except ValidationError as exc:
        return DiagnosticResult(
            model=model,
            schema_mode=schema_mode,
            query_id=query_id,
            valid=False,
            latency_ms=elapsed_ms,
            finish_reason=finish_reason,
            prefix_kind=prefix_kind,
            content_len=content_len,
            pydantic_errors=extract_pydantic_errors(exc),
            error_label="invalid_json",
        )

    return DiagnosticResult(
        model=model,
        schema_mode=schema_mode,
        query_id=query_id,
        valid=True,
        latency_ms=elapsed_ms,
        finish_reason=finish_reason,
        prefix_kind=prefix_kind,
        content_len=content_len,
        pydantic_errors=(),
        answer_status=parsed.status.value,
    )


def format_result_line(res: DiagnosticResult) -> str:
    """Formatea una línea legible de diagnóstico sin datos sensibles."""
    status = f"OK({res.answer_status})" if res.valid else f"FAIL({res.error_label})"
    errs = (
        ", ".join(f"{loc}:{etype}" for loc, etype in res.pydantic_errors)
        if res.pydantic_errors
        else "-"
    )
    return (
        f"{res.model} | {res.schema_mode.value} | {res.query_id} | {status} | "
        f"lat={res.latency_ms:.0f}ms | finish={res.finish_reason} | "
        f"prefix={res.prefix_kind} | len={res.content_len} | errs=[{errs}]"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Diagnóstico de modelos :free de OpenRouter con fragmentos reales."
    )
    parser.add_argument(
        "--diagnose-model",
        default="nvidia/nemotron-3.5-super-vl:free",
        help="Modelo actual a diagnosticar en 1 pregunta.",
    )
    parser.add_argument(
        "--candidates",
        nargs="*",
        default=list(_DEFAULT_CANDIDATES),
        help="Modelos candidatos de texto a evaluar.",
    )
    parser.add_argument(
        "--skip-diagnose",
        action="store_true",
        help="Omite la llamada inicial al modelo a diagnosticar.",
    )
    parser.add_argument(
        "--modes",
        nargs="*",
        default=[m.value for m in _DEFAULT_MODES],
        help="Modos de esquema a evaluar.",
    )
    parser.add_argument(
        "--disable-reasoning",
        action="store_true",
        help="Envía reasoning={'enabled': False} en extra_body (OpenRouter).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Sobrescribe llm_max_output_tokens para el diagnóstico.",
    )
    parser.add_argument(
        "--smoke-ids",
        nargs="*",
        default=list(_DEFAULT_SMOKE_IDS),
        help="IDs de smoke_queries.yaml a evaluar.",
    )
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=20.0,
        help="Timeout por llamada en segundos para el diagnóstico.",
    )
    args = parser.parse_args()

    settings = GenerationSettings()
    if settings.openrouter_api_key is None:
        print("ERROR: OPENROUTER_API_KEY no configurada en el entorno ni en .env.")
        return 1

    client = openai.OpenAI(
        api_key=settings.openrouter_api_key.get_secret_value(),
        base_url=OPENROUTER_BASE_URL,
        timeout=args.timeout_s,
        max_retries=0,
        default_headers={
            "HTTP-Referer": settings.openrouter_http_referer,
            "X-Title": settings.openrouter_app_title,
        },
    )

    queries = load_smoke_queries(tuple(args.smoke_ids))
    prepared = build_real_messages(queries)
    max_tokens = args.max_tokens or settings.llm_max_output_tokens

    if not args.skip_diagnose:
        qid, msgs = prepared[0]
        diag = probe_openrouter_once(
            client,
            model=args.diagnose_model,
            schema_mode=SchemaMode.JSON_SCHEMA_STRIPPED,
            query_id=qid,
            messages=msgs,
            max_tokens=max_tokens,
        )
        print("=== DIAGNÓSTICO ===", flush=True)
        print(format_result_line(diag), flush=True)

    modes = [SchemaMode(m) for m in args.modes]
    print("\n=== MATRIZ DE CANDIDATOS ===", flush=True)
    for model in args.candidates:
        for mode in modes:
            for qid, msgs in prepared:
                res = probe_openrouter_once(
                    client,
                    model=model,
                    schema_mode=mode,
                    query_id=qid,
                    messages=msgs,
                    max_tokens=max_tokens,
                    disable_reasoning=args.disable_reasoning,
                )
                print(format_result_line(res), flush=True)
                # Si el proveedor rechaza el modo o el modelo con 400/404, no gastar más cuota.
                if res.error_label in {"http_400", "http_404", "http_422"}:
                    break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
