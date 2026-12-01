"""CLI de la capa de recuperación: ``python -m finrag.retrieval index|rollback|search|bench``."""

from __future__ import annotations

import argparse
import json
import resource
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml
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
_DEFAULT_SMOKE_QUERIES = Path("backend/tests/retrieval/smoke_queries.yaml")


def _client(settings: RetrievalSettings) -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        timeout=settings.qdrant_timeout_s,
    )


def percentile(values: Sequence[float], q: float) -> float:
    """Calcula el percentil ``q`` (en ``[0, 100]``) mediante interpolación lineal."""
    if not values:
        raise ValueError("La secuencia de valores no puede estar vacía")
    if not (0.0 <= q <= 100.0):
        raise ValueError(f"El percentil debe estar en [0, 100], recibido: {q}")
    ordered = sorted(values)
    pos = (q / 100.0) * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])


def peak_rss_mb() -> float:
    """Memoria RSS pico del proceso actual en MiB (Linux KiB, macOS bytes)."""
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return raw / (1024.0 * 1024.0)
    return raw / 1024.0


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


def _run_bench(args: argparse.Namespace) -> None:
    if args.repeat < 1:
        raise ValueError("--repeat debe ser >= 1")
    if args.threads is not None:
        if args.threads < 1:
            raise ValueError("--threads debe ser >= 1")
        import torch  # importación perezosa (D10)

        torch.set_num_threads(args.threads)

    settings = RetrievalSettings()
    with args.queries.open("r", encoding="utf-8") as f:
        smoke_queries: list[dict[str, object]] = yaml.safe_load(f)

    if not smoke_queries:
        raise ValueError(f"No hay consultas en {args.queries}")

    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=args.device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    reranker = BgeReranker(
        model_name=settings.reranker_model,
        device=args.device,
        use_fp16=settings.use_fp16,
        max_length=args.rerank_max_length,
        batch_size=settings.rerank_batch_size,
    )
    searcher = HybridSearcher(_client(settings), embedder, settings)
    retriever = Retriever(searcher, reranker, settings)

    # Calentamiento (no se incluye en las mediciones).
    retriever.retrieve(
        str(smoke_queries[0]["query"]),
        mode=RetrievalMode.HYBRID_RERANK,
        tau=args.tau,
    )

    embed_lat: list[float] = []
    search_lat: list[float] = []
    rerank_lat: list[float] = []
    total_lat: list[float] = []

    for _ in range(args.repeat):
        for item in smoke_queries:
            trace = retriever.retrieve(
                str(item["query"]),
                mode=RetrievalMode.HYBRID_RERANK,
                tau=args.tau,
            )
            e_ms = trace.latencies.embed_ms
            s_ms = trace.latencies.search_ms
            r_ms = trace.latencies.rerank_ms or 0.0
            embed_lat.append(e_ms)
            search_lat.append(s_ms)
            rerank_lat.append(r_ms)
            total_lat.append(e_ms + s_ms + r_ms)

    summary = {
        "device": args.device,
        "threads": args.threads,
        "repeat": args.repeat,
        "rerank_max_length": args.rerank_max_length,
        "samples": len(total_lat),
        "p50_ms": {
            "embed": round(percentile(embed_lat, 50), 2),
            "search": round(percentile(search_lat, 50), 2),
            "rerank": round(percentile(rerank_lat, 50), 2),
            "total": round(percentile(total_lat, 50), 2),
        },
        "p95_ms": {
            "embed": round(percentile(embed_lat, 95), 2),
            "search": round(percentile(search_lat, 95), 2),
            "rerank": round(percentile(rerank_lat, 95), 2),
            "total": round(percentile(total_lat, 95), 2),
        },
        "peak_rss_mb": round(peak_rss_mb(), 2),
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    print(
        f"Bench hybrid_rerank (device={args.device}, threads={args.threads}, "
        f"max_length={args.rerank_max_length}, n={summary['samples']})"
    )
    print(f"{'Etapa':<10}  {'P50 (ms)':>10}  {'P95 (ms)':>10}")
    print("-" * 34)
    for stage in ("embed", "search", "rerank", "total"):
        print(f"{stage:<10}  {summary['p50_ms'][stage]:>10.2f}  {summary['p95_ms'][stage]:>10.2f}")
    print(f"RSS pico: {summary['peak_rss_mb']:.2f} MiB")


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de la CLI de ``finrag.retrieval``."""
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
    p_search.add_argument(
        "--norma",
        action="append",
        choices=[n.value for n in Norma],
        default=None,
    )
    p_search.add_argument("--articulo", default=None)
    p_search.add_argument("--json", action="store_true")
    p_search.set_defaults(func=_run_search)

    p_bench = sub.add_parser("bench", help="Mide latencias p50/p95 y RSS pico sobre humo.")
    p_bench.add_argument("--device", default="cpu")
    p_bench.add_argument("--threads", type=int, default=None)
    p_bench.add_argument("--repeat", type=int, default=3)
    p_bench.add_argument("--rerank-max-length", type=int, default=640)
    p_bench.add_argument("--tau", type=float, default=0.0)
    p_bench.add_argument("--queries", type=Path, default=_DEFAULT_SMOKE_QUERIES)
    p_bench.add_argument("--json", action="store_true")
    p_bench.set_defaults(func=_run_bench)

    return parser


def main(argv: list[str] | None = None) -> None:
    """Punto de entrada de la CLI."""
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
