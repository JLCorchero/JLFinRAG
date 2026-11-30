"""Integridad del corpus procesado real (T1.6), sobre ``data/processed/chunks.jsonl``.

Marcados ``@pytest.mark.corpus``: se saltan si el índice no existe (p. ej. en CI sin corpus).
Ejecución: ``uv run pytest -m corpus -o addopts="-q --strict-markers"``.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import pytest

from finrag.contracts import LegalChunk, LegalDocument, SourceFormat, UnitType
from finrag.ingest.catalog import load_catalog
from finrag.ingest.pipeline import (
    CHUNKS_FILENAME,
    DEFAULT_PROCESSED_DIR,
    SKIPPED_FILENAME,
    SUMMARY_FILENAME,
)
from finrag.ingest.stats import sha256_of

pytestmark = pytest.mark.corpus

MAX_TOKENS = 400
_BASE_NUMBER_RE = re.compile(r"^(\d+)")


@dataclass(frozen=True)
class CorpusView:
    catalog: dict[str, LegalDocument]
    catalog_order: dict[str, int]
    chunks: list[LegalChunk]
    skipped: list[dict[str, str]]
    chunks_path: Path


@pytest.fixture(scope="module")
def corpus() -> CorpusView:
    chunks_path = DEFAULT_PROCESSED_DIR / CHUNKS_FILENAME
    if not chunks_path.exists():
        pytest.skip(f"No existe '{chunks_path}': ejecuta `make ingest-parse`.")

    docs = load_catalog()
    lines = [line for line in chunks_path.read_text(encoding="utf-8").splitlines() if line]
    chunks = [LegalChunk.model_validate_json(line) for line in lines]

    skipped_path = DEFAULT_PROCESSED_DIR / SKIPPED_FILENAME
    skipped = (
        [json.loads(line) for line in skipped_path.read_text(encoding="utf-8").splitlines() if line]
        if skipped_path.exists()
        else []
    )
    return CorpusView(
        catalog={d.doc_id: d for d in docs},
        catalog_order={d.doc_id: i for i, d in enumerate(docs)},
        chunks=chunks,
        skipped=skipped,
        chunks_path=chunks_path,
    )


def _base_number(articulo: str) -> int:
    """'5 bis' → 5; '19' → 19."""
    match = _BASE_NUMBER_RE.match(articulo)
    assert match is not None, f"número de artículo no interpretable: {articulo!r}"
    return int(match.group(1))


def _units_in_order(chunks: list[LegalChunk], doc_id: str) -> list[LegalChunk]:
    """Primer chunk de cada unidad del documento, en el orden del índice."""
    seen: set[str] = set()
    firsts: list[LegalChunk] = []
    for chunk in chunks:
        if chunk.doc_id == doc_id and chunk.unit_id not in seen:
            seen.add(chunk.unit_id)
            firsts.append(chunk)
    return firsts


def test_catalogo_tiene_10_documentos(corpus: CorpusView) -> None:
    assert len(corpus.catalog) == 10


def test_todas_las_lineas_validan_como_legal_chunk(corpus: CorpusView) -> None:
    # La fixture ya ha validado cada línea con LegalChunk.model_validate_json.
    assert corpus.chunks, "chunks.jsonl no contiene chunks"


def test_chunk_id_unicos(corpus: CorpusView) -> None:
    ids = [c.chunk_id for c in corpus.chunks]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicated, f"chunk_id duplicados: {duplicated[:5]}"


def test_textos_no_vacios(corpus: CorpusView) -> None:
    vacios = [c.chunk_id for c in corpus.chunks if not c.text.strip()]
    assert not vacios, f"chunks con texto vacío: {vacios[:5]}"


def test_token_count_no_supera_400(corpus: CorpusView) -> None:
    excedidos = [(c.chunk_id, c.token_count) for c in corpus.chunks if c.token_count > MAX_TOKENS]
    assert not excedidos, f"chunks por encima de {MAX_TOKENS} tokens: {excedidos[:5]}"


def test_metadatos_coinciden_con_catalogo(corpus: CorpusView) -> None:
    errores: list[str] = []
    for chunk in corpus.chunks:
        doc = corpus.catalog.get(chunk.doc_id)
        if doc is None:
            errores.append(f"{chunk.chunk_id}: doc_id fuera del catálogo")
            continue
        if chunk.norma != doc.norma:
            errores.append(f"{chunk.chunk_id}: norma {chunk.norma} ≠ {doc.norma}")
        if chunk.short_label != doc.short_label:
            errores.append(f"{chunk.chunk_id}: short_label {chunk.short_label!r} ≠ catálogo")
        if str(chunk.url_oficial) != str(doc.url_oficial):
            errores.append(f"{chunk.chunk_id}: url_oficial distinta del catálogo")
    assert not errores, "\n".join(errores[:10])


def test_los_diez_documentos_estan_presentes(corpus: CorpusView) -> None:
    presentes = {c.doc_id for c in corpus.chunks}
    assert presentes == set(corpus.catalog), (
        f"documentos sin chunks: {sorted(set(corpus.catalog) - presentes)}"
    )


def test_orden_del_indice_respeta_el_catalogo(corpus: CorpusView) -> None:
    orden = [corpus.catalog_order[c.doc_id] for c in corpus.chunks]
    assert orden == sorted(orden), "chunks.jsonl no sigue el orden del catálogo"


def test_ue_articulos_contiguos_desde_1(corpus: CorpusView) -> None:
    """Para EUR-Lex, los números base de artículo son 1..N sin huecos (bis/ter son extras)."""
    errores: list[str] = []
    for doc_id, doc in corpus.catalog.items():
        if doc.source_format is not SourceFormat.EURLEX_HTML:
            continue
        bases = {
            _base_number(c.articulo)
            for c in corpus.chunks
            if c.doc_id == doc_id and c.unit_type is UnitType.ARTICULO and c.articulo
        }
        if not bases:
            errores.append(f"{doc.norma}: sin artículos")
            continue
        esperados = set(range(1, max(bases) + 1))
        if bases != esperados:
            errores.append(
                f"{doc.norma}: faltan artículos {sorted(esperados - bases)[:10]} "
                f"(máximo {max(bases)})"
            )
    assert not errores, "\n".join(errores)


def test_bde_normas_monotonas_y_huecos_declarados_como_derogadas(corpus: CorpusView) -> None:
    """BdE: el orden de las Normas es monótono y cada hueco consta como derogado en el log."""
    derogadas = {
        (r["doc_id"], r["unit_id"]) for r in corpus.skipped if r["reason"].startswith("derogada")
    }
    errores: list[str] = []
    for doc_id, doc in corpus.catalog.items():
        if doc.source_format is not SourceFormat.BOE_XML:
            continue
        normas = [
            (_base_number(c.articulo), c.unit_id)
            for c in _units_in_order(corpus.chunks, doc_id)
            if c.unit_type is UnitType.NORMA and c.articulo
        ]
        bases = [n for n, _ in normas]
        if bases != sorted(bases):
            errores.append(f"{doc.norma}: el orden de las Normas no es monótono")
        presentes = set(bases)
        for numero in range(min(presentes), max(presentes) + 1):
            if numero in presentes:
                continue
            if (doc_id, f"norma-{numero}") not in derogadas:
                errores.append(f"{doc.norma}: hueco en la Norma {numero} sin constar derogada")
    assert not errores, "\n".join(errores)


def test_sub_chunk_index_sin_huecos(corpus: CorpusView) -> None:
    grupos: dict[tuple[str, str], list[LegalChunk]] = defaultdict(list)
    for chunk in corpus.chunks:
        grupos[(chunk.doc_id, chunk.unit_id)].append(chunk)

    errores: list[str] = []
    for (doc_id, unit_id), chunks in grupos.items():
        totales = {c.sub_chunk_total for c in chunks}
        indices = sorted(c.sub_chunk_index for c in chunks)
        if len(totales) != 1:
            errores.append(f"{doc_id}/{unit_id}: sub_chunk_total inconsistente {totales}")
            continue
        total = totales.pop()
        if indices != list(range(total)):
            errores.append(f"{doc_id}/{unit_id}: sub_chunk_index {indices} ≠ 0..{total - 1}")
    assert not errores, "\n".join(errores[:10])


def test_summary_sha256_coincide_con_chunks(corpus: CorpusView) -> None:
    summary_path = DEFAULT_PROCESSED_DIR / SUMMARY_FILENAME
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["chunks_sha256"] == sha256_of(corpus.chunks_path)
