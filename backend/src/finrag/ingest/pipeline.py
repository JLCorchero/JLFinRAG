"""Orquestación de la ingesta del corpus: descarga verificada → parseo → chunking → salidas.

Salidas de ``parse`` en ``data/processed/``:

- ``chunks.jsonl``: un ``LegalChunk`` por línea, en orden estable (catálogo → ``source_order`` →
  ``sub_chunk_index``). Incluye considerandos; la exclusión del índice se hace en la Fase 2.
- ``skipped.jsonl``: ``{doc_id, unit_id, reason}`` por cada unidad descartada a propósito.
- ``ingest_summary.json``: nº de unidades y chunks por documento y ``sha256`` de ``chunks.jsonl``.

Y ``docs/corpus/STATS.md`` (ver ``finrag.ingest.stats``).

El paso ``parse`` es offline: exige que ``data/raw/`` esté completo y verificado contra
``docs/corpus/manifest.lock.json``. Toda la lógica vive aquí; ``__main__`` solo parsea argumentos.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from finrag.contracts import LegalChunk, LegalDocument, SourceFormat
from finrag.ingest import download as download_mod
from finrag.ingest.boe_parser import IMAGE_FORMULA_PLACEHOLDER, parse_boe
from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, load_catalog, raw_document_path
from finrag.ingest.chunker import TokenCounter, chunk_document, load_bge_m3_counter
from finrag.ingest.download import (
    DEFAULT_LOCK_PATH,
    DEFAULT_RAW_DIR,
    LockVerificationError,
    RawManifest,
    VersionType,
    verify_manifest_against_lock,
)
from finrag.ingest.eurlex_parser import parse_eurlex
from finrag.ingest.stats import DocVersion, generate_stats, sha256_of
from finrag.ingest.units import ParseResult

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROCESSED_DIR = REPO_ROOT / "data" / "processed"
DEFAULT_STATS_PATH = REPO_ROOT / "docs" / "corpus" / "STATS.md"

CHUNKS_FILENAME = "chunks.jsonl"
SKIPPED_FILENAME = "skipped.jsonl"
SUMMARY_FILENAME = "ingest_summary.json"
MAX_CHUNK_TOKENS = 400

_SUGGEST_DOWNLOAD = "Ejecuta primero `uv run python -m finrag.ingest download` para (re)descargar."


class IngestError(RuntimeError):
    """Error de la orquestación de ingesta (con mensaje accionable en español)."""


@dataclass(frozen=True)
class DocBuild:
    """Resultado de parsear y chunkear un documento del catálogo."""

    doc: LegalDocument
    version: DocVersion
    result: ParseResult
    chunks: list[LegalChunk]


@dataclass(frozen=True)
class ParseOutputs:
    """Rutas generadas por ``run_parse`` y el hash del índice de chunks."""

    chunks_path: Path
    skipped_path: Path
    summary_path: Path
    stats_path: Path
    chunks_sha256: str
    documents: list[DocBuild] = field(default_factory=list)


def load_verified_raw_manifest(
    catalog: Sequence[LegalDocument],
    *,
    raw_dir: Path,
    manifest_path: Path,
    lock_path: Path,
) -> RawManifest:
    """Comprueba que ``data/raw/`` está completo y coincide con el lockfile.

    Lanza ``IngestError`` con un mensaje que sugiere ``download`` si falta cualquier cosa.
    """
    if not manifest_path.exists():
        raise IngestError(f"No existe el manifest '{manifest_path}'. {_SUGGEST_DOWNLOAD}")
    try:
        manifest = RawManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise IngestError(f"El manifest '{manifest_path}' no es válido: {exc}") from exc

    try:
        verify_manifest_against_lock(manifest, lock_path)
    except LockVerificationError as exc:
        raise IngestError(f"{exc}\n{_SUGGEST_DOWNLOAD}") from exc

    entries = {entry.doc_id: entry for entry in manifest.documents}
    missing_entries = [doc.doc_id for doc in catalog if doc.doc_id not in entries]
    if missing_entries:
        raise IngestError(
            f"Faltan en el manifest los documentos {missing_entries}. {_SUGGEST_DOWNLOAD}"
        )

    problems: list[str] = []
    for doc in catalog:
        path = raw_document_path(doc, raw_dir)
        if not path.exists():
            problems.append(f"{doc.doc_id}: falta el fichero '{path}'")
            continue
        actual = sha256_of(path)
        if actual != entries[doc.doc_id].sha256:
            problems.append(f"{doc.doc_id}: el sha256 de '{path.name}' no coincide con el manifest")
    if problems:
        raise IngestError(
            "data/raw/ incompleto o alterado:\n- "
            + "\n- ".join(problems)
            + f"\n{_SUGGEST_DOWNLOAD}"
        )
    return manifest


def fecha_vigencia_for(doc: LegalDocument, version_type: VersionType, version_date: date) -> date:
    """Fecha de vigencia que se indexa para un documento UE (ADR-001 y catálogo).

    Consolidado → ``max(version_date, doc.fecha_aplicacion)``; original → ``fecha_aplicacion``.
    Para BOE el parser deriva la fecha del propio XML, así que este valor no se usa.
    """
    if version_type is VersionType.CONSOLIDADO:
        return max(version_date, doc.fecha_aplicacion)
    return doc.fecha_aplicacion


def parse_document(
    doc: LegalDocument,
    *,
    path: Path,
    version_type: VersionType,
    version_date: date,
    as_of: date | None = None,
) -> ParseResult:
    """Despacha al parser según ``source_format``; no soporta PDF (solo último recurso)."""
    try:
        if doc.source_format is SourceFormat.EURLEX_HTML:
            fecha = fecha_vigencia_for(doc, version_type, version_date)
            return parse_eurlex(path, doc, fecha)
        if doc.source_format is SourceFormat.BOE_XML:
            effective_as_of = as_of if as_of is not None else date.today()
            return parse_boe(path, doc, as_of=effective_as_of)
    except ValueError as exc:
        raise IngestError(f"Error al parsear {doc.doc_id}: {exc}") from exc
    raise IngestError(f"Formato no soportado para {doc.doc_id}: '{doc.source_format.value}'.")


def build_corpus(
    catalog: Sequence[LegalDocument],
    *,
    raw_dir: Path,
    manifest: RawManifest,
    counter: TokenCounter,
    as_of: date | None = None,
) -> list[DocBuild]:
    """Parsea y chunkea todos los documentos en el orden del catálogo."""
    effective_as_of = as_of if as_of is not None else date.today()
    entries = {entry.doc_id: entry for entry in manifest.documents}
    builds: list[DocBuild] = []
    for doc in catalog:
        entry = entries[doc.doc_id]
        path = raw_document_path(doc, raw_dir)
        result = parse_document(
            doc,
            path=path,
            version_type=entry.tipo,
            version_date=entry.version_date,
            as_of=effective_as_of,
        )
        chunks = chunk_document(result, doc, counter, max_tokens=MAX_CHUNK_TOKENS)
        version = DocVersion(
            tipo=entry.tipo.value,
            version_date=entry.version_date,
            fecha_vigencia=(
                max(u.fecha_vigencia for u in result.units)
                if result.units
                else fecha_vigencia_for(doc, entry.tipo, entry.version_date)
            ),
        )
        builds.append(DocBuild(doc=doc, version=version, result=result, chunks=chunks))
    return builds


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def write_processed_outputs(
    builds: Sequence[DocBuild],
    *,
    processed_dir: Path,
    stats_path: Path,
    catalog: Sequence[LegalDocument],
) -> ParseOutputs:
    """Escribe ``chunks.jsonl``, ``skipped.jsonl``, ``ingest_summary.json`` y ``STATS.md``."""
    chunk_lines: list[str] = []
    skipped_lines: list[str] = []
    summary_docs: list[dict[str, object]] = []

    formula_units_all: list[str] = []

    for build in builds:
        chunk_lines.extend(chunk.model_dump_json() + "\n" for chunk in build.chunks)
        for skipped in build.result.skipped:
            record = {
                "doc_id": build.doc.doc_id,
                "unit_id": skipped.unit_id,
                "reason": skipped.reason,
            }
            skipped_lines.append(json.dumps(record, ensure_ascii=False) + "\n")
        doc_formula_units = [
            u.unit_id for u in build.result.units if IMAGE_FORMULA_PLACEHOLDER in u.text
        ]
        formula_units_all.extend(f"{build.doc.doc_id}:{uid}" for uid in doc_formula_units)
        summary_docs.append(
            {
                "doc_id": build.doc.doc_id,
                "norma": build.doc.norma.value,
                "tipo": build.version.tipo,
                "version_date": build.version.version_date.isoformat(),
                "fecha_vigencia": build.version.fecha_vigencia.isoformat(),
                "unidades": len(build.result.units),
                "chunks": len(build.chunks),
                "excluidas": len(build.result.skipped),
                "formulas_en_imagen": doc_formula_units,
            }
        )

    chunks_path = processed_dir / CHUNKS_FILENAME
    skipped_path = processed_dir / SKIPPED_FILENAME
    summary_path = processed_dir / SUMMARY_FILENAME

    _write_text_atomic(chunks_path, "".join(chunk_lines))
    _write_text_atomic(skipped_path, "".join(skipped_lines))
    chunks_sha256 = sha256_of(chunks_path)

    summary = {
        "chunks_sha256": chunks_sha256,
        "chunks_total": sum(len(b.chunks) for b in builds),
        "excluidas_total": sum(len(b.result.skipped) for b in builds),
        "formulas_en_imagen": formula_units_all,
        "documentos": summary_docs,
    }
    _write_text_atomic(summary_path, json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    versions = {build.doc.doc_id: build.version for build in builds}
    generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=stats_path,
        catalog=catalog,
        versiones=versions,
    )
    return ParseOutputs(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        summary_path=summary_path,
        stats_path=stats_path,
        chunks_sha256=chunks_sha256,
        documents=list(builds),
    )


def run_download(
    *,
    force: bool = False,
    update_lock: bool = False,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    raw_dir: Path = DEFAULT_RAW_DIR,
    lock_path: Path = DEFAULT_LOCK_PATH,
) -> int:
    """Ejecuta la descarga reproducible (T1.1) y devuelve el código de salida."""
    argv = [
        "--catalog",
        str(catalog_path),
        "--raw-dir",
        str(raw_dir),
        "--lock-file",
        str(lock_path),
    ]
    if force:
        argv.append("--force")
    if update_lock:
        argv.append("--update-lock")
    return download_mod.main(argv)


def run_parse(
    *,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    raw_dir: Path = DEFAULT_RAW_DIR,
    manifest_path: Path | None = None,
    lock_path: Path = DEFAULT_LOCK_PATH,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    stats_path: Path = DEFAULT_STATS_PATH,
    counter_factory: Callable[[], TokenCounter] | None = None,
    as_of: date | None = None,
) -> ParseOutputs:
    """Parsea el corpus verificado y genera las salidas de ``data/processed/`` y STATS.

    ``counter_factory`` permite inyectar un contador de tokens (tests offline); por defecto se
    usa el tokenizer de ``BAAI/bge-m3`` (solo ``tokenizer.json``, sin pesos).
    """
    catalog = load_catalog(catalog_path)
    manifest_file = manifest_path if manifest_path is not None else raw_dir / "manifest.json"
    manifest = load_verified_raw_manifest(
        catalog,
        raw_dir=raw_dir,
        manifest_path=manifest_file,
        lock_path=lock_path,
    )
    counter = counter_factory() if counter_factory is not None else load_bge_m3_counter()
    execution_date = as_of if as_of is not None else date.today()
    builds = build_corpus(
        catalog,
        raw_dir=raw_dir,
        manifest=manifest,
        counter=counter,
        as_of=execution_date,
    )
    return write_processed_outputs(
        builds,
        processed_dir=processed_dir,
        stats_path=stats_path,
        catalog=catalog,
    )
