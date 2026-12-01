"""CLI extremo a extremo de la capa de generación: ``python -m finrag.generation ask ...``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from qdrant_client import QdrantClient

from finrag.contracts.api import QueryRequest
from finrag.contracts.generation import FinRAGResponse
from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode
from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings
from finrag.generation.engine import FinRAGEngine
from finrag.generation.providers import build_provider_chain
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import build_reranker
from finrag.retrieval.search import HybridSearcher

_DEFAULT_LLM_CACHE_DIR = Path("data/cache/llm")


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de la CLI de ``finrag.generation``."""
    parser = argparse.ArgumentParser(
        prog="finrag.generation",
        description="Consulta normativa extremo a extremo (recuperación + generación + citas).",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_ask = sub.add_parser("ask", help="Responde una consulta normativa con citas verificadas.")
    p_ask.add_argument("query", help="Texto de la pregunta normativa.")
    p_ask.add_argument(
        "--tau",
        type=float,
        default=None,
        help="Umbral tau del gate de reranker en [0, 1] (obligatorio en hybrid_rerank, D5).",
    )
    p_ask.add_argument(
        "--mode",
        choices=[m.value for m in RetrievalMode],
        default=RetrievalMode.HYBRID_RERANK.value,
        help="Modo de recuperación (por defecto: hybrid_rerank).",
    )
    p_ask.add_argument(
        "--norma",
        action="append",
        choices=[n.value for n in Norma],
        default=None,
        help="Filtra por norma oficial (repetible).",
    )
    p_ask.add_argument(
        "--articulo",
        default=None,
        help="Filtra por número de artículo/norma (opcional).",
    )
    p_ask.add_argument(
        "--json",
        action="store_true",
        help="Imprime el FinRAGResponse completo en formato JSON.",
    )
    p_ask.add_argument(
        "--no-cache",
        action="store_true",
        help="Desactiva la caché en disco de respuestas LLM.",
    )
    p_ask.set_defaults(func=_run_ask)
    return parser


def _validate_ask_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Valida reglas de CLI que dependen de la combinación de flags (D5)."""
    mode = RetrievalMode(args.mode)
    if mode is RetrievalMode.HYBRID_RERANK and args.tau is None:
        parser.error(
            "--tau es obligatorio en modo 'hybrid_rerank' (D5: umbral explícito sin valor por "
            "defecto; usa p. ej. --tau 0.1 como valor provisional no calibrado)."
        )
    if args.tau is not None and not 0.0 <= args.tau <= 1.0:
        parser.error("--tau debe estar en el rango [0, 1].")


def build_engine(*, mode: RetrievalMode, tau: float | None, no_cache: bool) -> FinRAGEngine:
    """Construye ``Retriever``, ``FallbackChain`` y ``FinRAGEngine`` desde settings."""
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
    reranker = build_reranker(ret_settings) if mode is RetrievalMode.HYBRID_RERANK else None
    searcher = HybridSearcher(client, embedder, ret_settings)
    retriever = Retriever(searcher, reranker, ret_settings)

    gen_settings = GenerationSettings()
    if no_cache:
        gen_settings = gen_settings.model_copy(update={"llm_cache_dir": None})
        chain = build_provider_chain(gen_settings, cache=None)
    else:
        cache_dir = gen_settings.llm_cache_dir or _DEFAULT_LLM_CACHE_DIR
        chain = build_provider_chain(gen_settings, cache=LLMCache(cache_dir))

    return FinRAGEngine(retriever, chain, tau=tau)


def format_response(response: FinRAGResponse, *, tau: float | None = None) -> str:
    """Formatea ``FinRAGResponse`` para lectura humana con estado, citas, intentos y latencias."""
    lines: list[str] = []
    if tau is not None:
        lines.append(
            f"Aviso: tau={tau:.4g} es un valor provisional NO calibrado (calibración en Fase 4)."
        )

    lines.append(f"Estado: {response.status.value}")
    if response.abstention_reason is not None:
        lines.append(f"Motivo de abstención: {response.abstention_reason.value}")
    provider = response.llm_provider or "-"
    model = response.llm_model or "-"
    lines.append(f"Proveedor / modelo: {provider} / {model}")

    lines.append("")
    lines.append("Respuesta:")
    lines.append(response.answer)

    lines.append("")
    lines.append("Citas:")
    if response.citations:
        for cit in response.citations:
            lines.append(f"  [{cit.citation_id}] {cit.label} — {cit.url_oficial}")
    else:
        lines.append("  (ninguna)")

    lines.append("")
    lines.append("Intentos LLM:")
    if response.generation is not None and response.generation.attempts:
        for idx, att in enumerate(response.generation.attempts, start=1):
            status_part = f" http={att.http_status}" if att.http_status is not None else ""
            lines.append(
                f"  {idx}. {att.provider}/{att.model} -> {att.outcome.value} "
                f"({att.latency_ms:.1f} ms{status_part})"
            )
    else:
        lines.append("  (sin llamadas al LLM)")

    lat = response.retrieval_trace.latencies
    rerank_part = f"{lat.rerank_ms:.1f} ms" if lat.rerank_ms is not None else "-"
    llm_part = f"{response.generation.llm_ms:.1f} ms" if response.generation is not None else "-"
    verify_part = (
        f"{response.generation.verify_ms:.1f} ms"
        if response.generation is not None and response.generation.verify_ms is not None
        else "-"
    )

    lines.append("")
    lines.append(
        "Latencias: "
        f"embed={lat.embed_ms:.1f} ms | "
        f"search={lat.search_ms:.1f} ms | "
        f"rerank={rerank_part} | "
        f"llm={llm_part} | "
        f"verify={verify_part} | "
        f"total={response.latency_ms:.1f} ms"
    )
    return "\n".join(lines)


def _run_ask(args: argparse.Namespace) -> None:
    mode = RetrievalMode(args.mode)
    normas = [Norma(n) for n in (args.norma or [])]
    filters = QueryFilters(normas=normas, articulo=args.articulo)
    engine = build_engine(mode=mode, tau=args.tau, no_cache=args.no_cache)
    response = engine.answer(QueryRequest(query=args.query, filters=filters, mode=mode))

    if args.json:
        if args.tau is not None:
            print(
                f"Aviso: tau={args.tau:.4g} es un valor provisional NO calibrado "
                "(calibración en Fase 4).",
                file=sys.stderr,
            )
        print(response.model_dump_json(indent=2))
    else:
        print(format_response(response, tau=args.tau))


def main(argv: list[str] | None = None) -> None:
    """Punto de entrada de la CLI de generación."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.comando == "ask":
        _validate_ask_args(parser, args)
    args.func(args)


if __name__ == "__main__":
    main()
