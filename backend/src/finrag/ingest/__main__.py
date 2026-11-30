"""CLI de la ingesta del corpus FinRAG.

Uso (desde la raíz del repositorio)::

    uv run python -m finrag.ingest download [--force] [--update-lock]
    uv run python -m finrag.ingest parse
    uv run python -m finrag.ingest all [--force] [--update-lock]

``parse`` es offline: exige ``data/raw/`` completo y verificado contra el lockfile. Las salidas
van a ``data/processed/`` y ``docs/corpus/STATS.md``. Ver ``backend/README.md``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, CatalogError
from finrag.ingest.chunker import TokenCounter
from finrag.ingest.download import DEFAULT_LOCK_PATH, DEFAULT_RAW_DIR, DownloadError
from finrag.ingest.pipeline import (
    DEFAULT_PROCESSED_DIR,
    DEFAULT_STATS_PATH,
    IngestError,
    ParseOutputs,
    run_download,
    run_parse,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m finrag.ingest",
        description="Ingesta del corpus normativo de FinRAG: download, parse o all.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True, metavar="comando")

    paths = argparse.ArgumentParser(add_help=False)
    paths.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG_PATH)
    paths.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    paths.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK_PATH)
    paths.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    paths.add_argument("--stats-path", type=Path, default=DEFAULT_STATS_PATH)

    download_flags = argparse.ArgumentParser(add_help=False)
    download_flags.add_argument(
        "--force", action="store_true", help="Vuelve a descargar aunque ya exista el fichero."
    )
    download_flags.add_argument(
        "--update-lock",
        action="store_true",
        help="Regenera docs/corpus/manifest.lock.json y muestra el diff.",
    )

    subparsers.add_parser(
        "download",
        parents=[paths, download_flags],
        help="Descarga y verifica el corpus oficial (requiere red).",
    )
    subparsers.add_parser(
        "parse",
        parents=[paths],
        help="Parsea data/raw (offline) y genera chunks, skipped, resumen y STATS.",
    )
    subparsers.add_parser(
        "all",
        parents=[paths, download_flags],
        help="download seguido de parse.",
    )
    return parser


def _print_parse_report(outputs: ParseOutputs) -> None:
    print("Ingesta (parse) completada:")
    for build in outputs.documents:
        print(
            f"  {build.doc.doc_id:<18} unidades={len(build.result.units):<4} "
            f"chunks={len(build.chunks):<5} excluidas={len(build.result.skipped)}"
        )
    print(f"chunks.jsonl sha256={outputs.chunks_sha256}")
    print(f"Salidas: {outputs.chunks_path.parent}/ y {outputs.stats_path}")


def main(
    argv: Sequence[str] | None = None,
    *,
    counter_factory: Callable[[], TokenCounter] | None = None,
) -> int:
    """Punto de entrada. ``counter_factory`` permite inyectar un contador de tokens en tests."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _build_parser().parse_args(argv)

    try:
        if args.comando in ("download", "all"):
            code = run_download(
                force=args.force,
                update_lock=args.update_lock,
                catalog_path=args.catalog,
                raw_dir=args.raw_dir,
                lock_path=args.lock_file,
            )
            if code != 0:
                return code

        if args.comando in ("parse", "all"):
            outputs = run_parse(
                catalog_path=args.catalog,
                raw_dir=args.raw_dir,
                lock_path=args.lock_file,
                processed_dir=args.processed_dir,
                stats_path=args.stats_path,
                counter_factory=counter_factory,
            )
            _print_parse_report(outputs)
    except (IngestError, CatalogError, DownloadError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
