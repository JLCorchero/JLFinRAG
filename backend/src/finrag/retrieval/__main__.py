"""CLI de la capa de recuperación: ``python -m finrag.retrieval index|rollback|search``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qdrant_client import QdrantClient

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.indexer import build_index, rollback
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import BgeReranker
from finrag.retrieval.search import HybridSearcher

_DEFAULT_CHUNKS = Path("data/processed/chunks.jsonl")
_DEFAULT_CACHE_DIR = Path("data/processed/embeddings")


def _client(settings: RetrievalSettings) -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        timeout=settings.qdrant_timeout_s,
    )


def _run_index(args: argparse.Namespace) -> None:
    settings = RetrievalSettings()
    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    reporte = build_index(
        _client(settings),
        args.chunks,
        embedder,
        alias=settings.qdrant_collection_alias,
        cache_dir=args.cache_dir,
        force=args.force,
    )
    print(json.dumps(reporte.model_dump(mode="json"), ensure_ascii=False, indent=2))


def _run_rollback(args: argparse.Namespace) -> None:
    settings = RetrievalSettings()
    destino = rollback(_client(settings), alias=settings.qdrant_collection_alias)
    print(json.dumps({"rolled_back_to": destino}, ensure_ascii=False, indent=2))


def _format_score(value: float | None) -> str:
    return "-" if value is None else f"{value:.4f}"


def _print_trace_table(trace: RetrievalTrace) -> None:
    print(
        f"Modo: {trace.mode.value} | Gate: {'PASS' if trace.gate_passed else 'ABSTAIN'} | "
        f"embed={trace.latencies.embed_ms:.1f}ms search={trace.latencies.search_ms:.1f}ms"
        + (
            f" rerank={trace.latencies.rerank_ms:.1f}ms"
            if trace.latencies.rerank_ms is not None
            else ""
        )
    )
    if not trace.final:
        print("Sin resultados.")
        return

    header = (
        f"{'Rank':>4}  {'ID':>3}  {'Cita':<36}  "
        f"{'Dense':>7}  {'Sparse':>7}  {'RRF':>7}  {'Rerank':>7}"
    )
    print(header)
    print("-" * len(header))
    for item in trace.final:
        cita = item.chunk.citation_label[:36]
        print(
            f"{item.final_rank:>4}  {item.citation_id:>3}  {cita:<36}  "
            f"{_format_score(item.dense_score):>7}  "
            f"{_format_score(item.sparse_score):>7}  "
            f"{_format_score(item.rrf_score):>7}  "
            f"{_format_score(item.rerank_score):>7}"
        )


def _run_search(args: argparse.Namespace) -> None:
    settings = RetrievalSettings()
    mode = RetrievalMode(args.mode)
    normas = [Norma(n) for n in (args.norma or [])]
    filters = QueryFilters(normas=normas, articulo=args.articulo)

    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    reranker = (
        BgeReranker(
            model_name=settings.reranker_model,
            device=settings.embed_device,
            use_fp16=settings.use_fp16,
            max_length=settings.rerank_max_length,
            batch_size=settings.rerank_batch_size,
        )
        if mode is RetrievalMode.HYBRID_RERANK
        else None
    )

    searcher = HybridSearcher(_client(settings), embedder, settings)
    retriever = Retriever(searcher, reranker, settings)
    trace = retriever.retrieve(args.query, filters=filters, mode=mode, tau=args.tau)

    if args.json:
        print(trace.model_dump_json(indent=2))
    else:
        _print_trace_table(trace)


def main(argv: list[str] | None = None) -> None:
    """Punto de entrada de la CLI."""
    parser = argparse.ArgumentParser(prog="finrag.retrieval", description="Indexación y búsqueda.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_index = sub.add_parser("index", help="Indexa el corpus en Qdrant (blue-green).")
    p_index.add_argument("--chunks", type=Path, default=_DEFAULT_CHUNKS)
    p_index.add_argument("--force", action="store_true")
    p_index.add_argument("--cache-dir", type=Path, default=_DEFAULT_CACHE_DIR)
    p_index.set_defaults(func=_run_index)

    p_rollback = sub.add_parser("rollback", help="Vuelve a la colección anterior.")
    p_rollback.set_defaults(func=_run_rollback)

    p_search = sub.add_parser("search", help="Ejecuta una consulta sobre el índice.")
    p_search.add_argument("query", help="Texto de la consulta.")
    p_search.add_argument(
        "--mode",
        choices=[m.value for m in RetrievalMode],
        default=RetrievalMode.HYBRID_RERANK.value,
    )
    p_search.add_argument("--tau", type=float, default=None)
    p_search.add_argument("--norma", action="append", default=None)
    p_search.add_argument("--articulo", default=None)
    p_search.add_argument("--json", action="store_true")
    p_search.set_defaults(func=_run_search)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
