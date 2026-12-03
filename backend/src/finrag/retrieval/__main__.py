"""CLI de la capa de recuperación: ``python -m finrag.retrieval index|rollback|search|bench``."""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from qdrant_client import QdrantClient

from finrag.contracts.legal import LegalChunk, Norma
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.indexer import build_index, rollback
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import Reranker, _hf_load_kwargs, build_reranker
from finrag.retrieval.scope import format_embedding_text, load_catalog_titles
from finrag.retrieval.search import HybridSearcher

_DEFAULT_CHUNKS = Path("data/processed/chunks.jsonl")
_DEFAULT_CACHE_DIR = Path("data/processed/embeddings")
_DEFAULT_SMOKE_QUERIES = Path("backend/tests/retrieval/smoke_queries.yaml")
_DEFAULT_BENCH_PAIRS = Path("backend/tests/fixtures/retrieval/bench_pairs.json")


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


def peak_rss_mb(who: int = resource.RUSAGE_SELF) -> float:
    """Memoria RSS pico del proceso (o hijos con ``RUSAGE_CHILDREN``) en MiB."""
    raw = resource.getrusage(who).ru_maxrss
    if sys.platform == "darwin":
        return raw / (1024.0 * 1024.0)
    return raw / 1024.0


def get_cpu_info() -> dict[str, Any]:
    """Lee modelo de CPU, soporte VNNI y número de procesadores lógicos."""
    cpu_model: str | None = None
    cpu_flags_vnni = False
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        try:
            for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if cpu_model is None and line.lower().startswith("model name"):
                    _, _, value = line.partition(":")
                    if value.strip():
                        cpu_model = value.strip()
                elif line.lower().startswith("flags"):
                    _, _, value = line.partition(":")
                    flags = set(value.strip().split())
                    if "avx512_vnni" in flags or "avx_vnni" in flags:
                        cpu_flags_vnni = True
        except OSError:
            pass

    if not cpu_model:
        cpu_model = platform.processor() or platform.machine() or "unknown"

    return {
        "cpu_model": cpu_model,
        "cpu_flags_vnni": cpu_flags_vnni,
        "nproc": os.cpu_count() or 1,
    }


def _run_index(args: argparse.Namespace) -> None:
    import logging

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = RetrievalSettings()
    scope_variant = bool(args.scope_variant or settings.index_scope_variant)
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
        scope_variant=scope_variant,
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
    reranker = build_reranker(settings) if mode is RetrievalMode.HYBRID_RERANK else None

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
        torch.set_num_interop_threads(1)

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
    reranker = build_reranker(
        settings,
        device=args.device,
        max_length=args.rerank_max_length,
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


def _run_export_bench_pairs(args: argparse.Namespace) -> None:
    """Exporta los 20 candidatos híbridos por consulta de humo para benchmarking sin Qdrant."""
    settings = RetrievalSettings()
    with args.queries.open("r", encoding="utf-8") as f:
        smoke_queries: list[dict[str, Any]] = yaml.safe_load(f)

    if not smoke_queries:
        raise ValueError(f"No hay consultas en {args.queries}")

    embedder = BgeM3Embedder(
        model_name=settings.embedding_model,
        device=settings.embed_device,
        use_fp16=settings.use_fp16,
        batch_size=settings.embed_batch_size,
    )
    searcher = HybridSearcher(_client(settings), embedder, settings)
    retriever = Retriever(searcher, None, settings)

    catalog_titles = load_catalog_titles() if settings.index_scope_variant else None
    exported: list[dict[str, Any]] = []
    for item in smoke_queries:
        query = str(item["query"])
        trace = retriever.retrieve(query, mode=RetrievalMode.HYBRID)
        exported.append(
            {
                "id": item.get("id"),
                "query": query,
                "expected_article_ids": list(item.get("expected_article_ids", [])),
                "candidates": [
                    {
                        "chunk_id": cand.chunk.chunk_id,
                        "article_id": cand.chunk.article_id,
                        "embedding_text": format_embedding_text(
                            cand.chunk,
                            scope_variant=settings.index_scope_variant,
                            catalog_titles=catalog_titles,
                        ),
                    }
                    for cand in trace.candidates
                ],
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(exported, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Exportadas {len(exported)} consultas a {args.output}")


def run_rerank_benchmark(
    pairs_data: Sequence[dict[str, Any]],
    reranker: Reranker,
    *,
    top_k_candidates: int,
    repeat: int,
) -> dict[str, Any]:
    """Ejecuta el benchmark de reranker sobre pares fijos (con calentamiento medido)."""
    if not pairs_data:
        raise ValueError("El fichero de pares está vacío")
    if repeat < 1:
        raise ValueError("--repeat debe ser >= 1")
    if top_k_candidates < 1:
        raise ValueError("--top-k-candidates debe ser >= 1")

    first = pairs_data[0]
    first_candidates = first["candidates"][:top_k_candidates]
    t_load = time.perf_counter()
    load_fn = getattr(reranker, "load", None)
    if callable(load_fn):
        load_fn()
    load_ms = round((time.perf_counter() - t_load) * 1000.0, 2)

    t_first = time.perf_counter()
    reranker.score(str(first["query"]), [str(c["embedding_text"]) for c in first_candidates])
    first_inference_ms = round((time.perf_counter() - t_first) * 1000.0, 2)
    cold_start_ms = round(load_ms + first_inference_ms, 2)

    rerank_lat: list[float] = []
    top5_hits = 0
    per_query: list[dict[str, Any]] = []

    for rep_idx in range(repeat):
        for item in pairs_data:
            query = str(item["query"])
            candidates = list(item["candidates"])[:top_k_candidates]
            passages = [str(c["embedding_text"]) for c in candidates]

            t0 = time.perf_counter()
            scores = reranker.score(query, passages)
            rerank_lat.append((time.perf_counter() - t0) * 1000.0)

            if rep_idx == 0:
                ranked = sorted(
                    zip(candidates, scores, range(len(candidates)), strict=True),
                    key=lambda row: (-row[1], row[2]),
                )
                expected = {str(a) for a in item.get("expected_article_ids", [])}
                best_expected_rank: int | None = None
                for rank_idx, (cand, _, _) in enumerate(ranked, start=1):
                    if str(cand["article_id"]) in expected:
                        best_expected_rank = rank_idx
                        break
                hit = best_expected_rank is not None and best_expected_rank <= 5
                if hit:
                    top5_hits += 1
                per_query.append(
                    {
                        "query": query,
                        "hit": hit,
                        "best_expected_rank": best_expected_rank,
                    }
                )

    cpu_info = get_cpu_info()
    return {
        "samples": len(rerank_lat),
        "queries": len(pairs_data),
        "load_ms": load_ms,
        "first_inference_ms": first_inference_ms,
        "cold_start_ms": cold_start_ms,
        "rerank_p50_ms": round(percentile(rerank_lat, 50), 2),
        "rerank_p95_ms": round(percentile(rerank_lat, 95), 2),
        "peak_rss_mb": round(peak_rss_mb(resource.RUSAGE_SELF), 2),
        "peak_rss_children_mb": round(peak_rss_mb(resource.RUSAGE_CHILDREN), 2),
        **cpu_info,
        "quality": {
            "top5_hits": top5_hits,
            "total_queries": len(pairs_data),
        },
        "per_query": per_query,
    }


def _run_bench_rerank(args: argparse.Namespace) -> None:
    if args.repeat < 1:
        raise ValueError("--repeat debe ser >= 1")
    if args.batch_size is not None and args.batch_size < 1:
        raise ValueError("--batch-size debe ser >= 1")
    if args.backend == "flag" and args.model != "BAAI/bge-reranker-v2-m3":
        raise ValueError(
            "El backend 'flag' solo admite el modelo por defecto 'BAAI/bge-reranker-v2-m3'"
        )
    if args.per_channel and args.backend != "onnx-int8":
        raise ValueError("--per-channel solo es válido con --backend onnx-int8")
    if args.threads is not None:
        if args.threads < 1:
            raise ValueError("--threads debe ser >= 1")
        if args.backend != "onnx-int8":
            import torch  # importación perezosa (D10)

            torch.set_num_threads(args.threads)
            torch.set_num_interop_threads(1)

    pairs_data: list[dict[str, Any]] = json.loads(args.pairs.read_text(encoding="utf-8"))
    settings = RetrievalSettings()
    effective_batch_size = (
        settings.rerank_batch_size if args.batch_size is None else args.batch_size
    )
    reranker = build_reranker(
        settings,
        backend=args.backend,
        model_name=args.model,
        device="cpu",
        max_length=args.max_length,
        batch_size=effective_batch_size,
        threads=args.threads,
        per_channel=args.per_channel,
    )
    metrics = run_rerank_benchmark(
        pairs_data,
        reranker,
        top_k_candidates=args.top_k_candidates,
        repeat=args.repeat,
    )
    summary = {
        "model": args.model,
        "backend": args.backend,
        "top_k_candidates": args.top_k_candidates,
        "batch_size": effective_batch_size,
        "per_channel": bool(args.per_channel),
        "threads": args.threads,
        "repeat": args.repeat,
        "max_length": args.max_length,
        **metrics,
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    print(
        f"Bench reranker (model={args.model}, backend={args.backend}, "
        f"top_k={args.top_k_candidates}, batch_size={effective_batch_size}, "
        f"per_channel={args.per_channel}, threads={args.threads}, "
        f"max_length={args.max_length}, n={summary['samples']})"
    )
    print(
        f"CPU:        {summary['cpu_model']} (nproc={summary['nproc']}, "
        f"vnni={summary['cpu_flags_vnni']})"
    )
    print(
        f"cold start: {summary['cold_start_ms']:.2f} ms "
        f"(load={summary['load_ms']:.2f} ms, first_inf={summary['first_inference_ms']:.2f} ms)"
    )
    print(f"rerank p50: {summary['rerank_p50_ms']:.2f} ms")
    print(f"rerank p95: {summary['rerank_p95_ms']:.2f} ms")
    print(
        f"RSS pico:   {summary['peak_rss_mb']:.2f} MiB "
        f"(hijos: {summary['peak_rss_children_mb']:.2f} MiB)"
    )
    q = summary["quality"]
    print(f"Calidad:    {q['top5_hits']}/{q['total_queries']} en top-5")
    for pq in summary["per_query"]:
        estado = "HIT" if pq["hit"] else "MISS"
        print(f"  [{estado}] rank={pq['best_expected_rank']} | {pq['query']}")


def compute_overlength_report(
    pairs_data: Sequence[dict[str, Any]],
    tokenizer: Any,
    *,
    max_length: int,
    chunks_path: Path | None = None,
) -> dict[str, Any]:
    """Calcula estadísticas de longitud y truncado para pares y chunks del corpus."""
    if max_length < 1:
        raise ValueError("--max-length debe ser >= 1")
    if not pairs_data:
        raise ValueError("El fichero de pares está vacío")

    pair_lengths: list[int] = []
    for item in pairs_data:
        query = str(item["query"])
        passages = [str(c["embedding_text"]) for c in item["candidates"]]
        if not passages:
            continue
        encoded = tokenizer(
            [query] * len(passages),
            passages,
            truncation=False,
            add_special_tokens=True,
        )
        pair_lengths.extend(len(ids) for ids in encoded["input_ids"])

    total_pairs = len(pair_lengths)
    overlength_pairs = sum(1 for length in pair_lengths if length > max_length)
    overlength_pct = round((overlength_pairs / total_pairs) * 100.0, 2) if total_pairs else 0.0

    report: dict[str, Any] = {
        "max_length": max_length,
        "pairs": {
            "total": total_pairs,
            "overlength": overlength_pairs,
            "overlength_pct": overlength_pct,
            "p50_tokens": round(percentile(pair_lengths, 50), 2) if pair_lengths else 0.0,
            "p95_tokens": round(percentile(pair_lengths, 95), 2) if pair_lengths else 0.0,
            "max_tokens": max(pair_lengths, default=0),
        },
        "corpus_chunks": None,
    }

    if chunks_path is not None and chunks_path.exists():
        chunk_texts: list[str] = []
        with chunks_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                row = json.loads(stripped)
                if "embedding_text" in row:
                    chunk_texts.append(str(row["embedding_text"]))
                else:
                    chunk_texts.append(LegalChunk.model_validate(row).embedding_text)

        chunk_lengths: list[int] = []
        for start in range(0, len(chunk_texts), 128):
            batch = chunk_texts[start : start + 128]
            encoded = tokenizer(batch, truncation=False, add_special_tokens=True)
            chunk_lengths.extend(len(ids) for ids in encoded["input_ids"])

        total_chunks = len(chunk_lengths)
        over_512 = sum(1 for length in chunk_lengths if length > 512)
        over_512_pct = round((over_512 / total_chunks) * 100.0, 2) if total_chunks else 0.0
        report["corpus_chunks"] = {
            "path": str(chunks_path),
            "total": total_chunks,
            "p50_tokens": round(percentile(chunk_lengths, 50), 2) if chunk_lengths else 0.0,
            "p95_tokens": round(percentile(chunk_lengths, 95), 2) if chunk_lengths else 0.0,
            "max_tokens": max(chunk_lengths, default=0),
            "over_512": over_512,
            "over_512_pct": over_512_pct,
        }

    return report


def _run_overlength_report(args: argparse.Namespace) -> None:
    if args.max_length < 1:
        raise ValueError("--max-length debe ser >= 1")
    from transformers import AutoTokenizer  # importación perezosa (D10)

    pairs_data: list[dict[str, Any]] = json.loads(args.pairs.read_text(encoding="utf-8"))
    settings = RetrievalSettings()
    tokenizer = AutoTokenizer.from_pretrained(
        args.model, **_hf_load_kwargs(settings.reranker_revision)
    )
    report = {
        "model": args.model,
        **compute_overlength_report(
            pairs_data,
            tokenizer,
            max_length=args.max_length,
            chunks_path=args.chunks,
        ),
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    p = report["pairs"]
    print(f"Overlength report (model={args.model}, max_length={args.max_length})")
    print(
        f"Pares: {p['overlength']}/{p['total']} ({p['overlength_pct']:.2f}%) > {args.max_length} "
        f"| p50={p['p50_tokens']:.1f} p95={p['p95_tokens']:.1f} max={p['max_tokens']}"
    )
    chunks = report["corpus_chunks"]
    if chunks is not None:
        print(
            f"Corpus ({chunks['total']} chunks): p50={chunks['p50_tokens']:.1f} "
            f"p95={chunks['p95_tokens']:.1f} max={chunks['max_tokens']} | "
            f">512={chunks['over_512']} ({chunks['over_512_pct']:.2f}%)"
        )
    else:
        print(f"Corpus: no encontrado en {args.chunks}")


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de la CLI de ``finrag.retrieval``."""
    parser = argparse.ArgumentParser(prog="finrag.retrieval", description="Indexación y búsqueda.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_index = sub.add_parser("index", help="Indexa el corpus en Qdrant (blue-green).")
    p_index.add_argument("--chunks", type=Path, default=_DEFAULT_CHUNKS)
    p_index.add_argument("--force", action="store_true")
    p_index.add_argument("--cache-dir", type=Path, default=_DEFAULT_CACHE_DIR)
    p_index.add_argument(
        "--scope-variant",
        action="store_true",
        help="Variante P1-10: indexa en colección separada con ámbito de RTS sin mover el alias.",
    )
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
    p_bench.add_argument("--rerank-max-length", type=int, default=512)
    p_bench.add_argument("--tau", type=float, default=0.0)
    p_bench.add_argument("--queries", type=Path, default=_DEFAULT_SMOKE_QUERIES)
    p_bench.add_argument("--json", action="store_true")
    p_bench.set_defaults(func=_run_bench)

    p_export = sub.add_parser(
        "export-bench-pairs",
        help="Exporta los candidatos híbridos de humo para benchmarking sin Qdrant.",
    )
    p_export.add_argument("--queries", type=Path, default=_DEFAULT_SMOKE_QUERIES)
    p_export.add_argument("--output", type=Path, default=_DEFAULT_BENCH_PAIRS)
    p_export.set_defaults(func=_run_export_bench_pairs)

    p_bench_rerank = sub.add_parser(
        "bench-rerank",
        help="Mide solo el reranker sobre un fichero de pares fijos.",
    )
    p_bench_rerank.add_argument("--pairs", type=Path, default=_DEFAULT_BENCH_PAIRS)
    p_bench_rerank.add_argument(
        "--backend",
        choices=["flag", "transformers", "onnx-int8"],
        default="flag",
    )
    p_bench_rerank.add_argument(
        "--top-k-candidates",
        type=int,
        choices=[20, 10],
        default=20,
    )
    p_bench_rerank.add_argument("--threads", type=int, default=None)
    p_bench_rerank.add_argument("--repeat", type=int, default=3)
    p_bench_rerank.add_argument("--max-length", type=int, default=640)
    p_bench_rerank.add_argument("--batch-size", type=int, default=None)
    p_bench_rerank.add_argument("--model", default="BAAI/bge-reranker-v2-m3")
    p_bench_rerank.add_argument("--per-channel", action="store_true")
    p_bench_rerank.add_argument("--json", action="store_true")
    p_bench_rerank.set_defaults(func=_run_bench_rerank)

    p_overlength = sub.add_parser(
        "overlength-report",
        help="Mide cuántos pares y chunks superan max_length con el tokenizer del modelo.",
    )
    p_overlength.add_argument("--pairs", type=Path, default=_DEFAULT_BENCH_PAIRS)
    p_overlength.add_argument("--model", default="BAAI/bge-reranker-v2-m3")
    p_overlength.add_argument("--max-length", type=int, default=640)
    p_overlength.add_argument("--chunks", type=Path, default=_DEFAULT_CHUNKS)
    p_overlength.add_argument("--json", action="store_true")
    p_overlength.set_defaults(func=_run_overlength_report)

    return parser


def main(argv: list[str] | None = None) -> None:
    """Punto de entrada de la CLI."""
    from finrag.retrieval.config import RetrievalSettings, configure_torch_determinism

    configure_torch_determinism(RetrievalSettings().torch_threads)
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
