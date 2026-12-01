"""CLI de la capa de recuperación: ``python -m finrag.retrieval index|rollback``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qdrant_client import QdrantClient

from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import BgeM3Embedder
from finrag.retrieval.indexer import build_index, rollback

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

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
