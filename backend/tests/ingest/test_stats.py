"""Tests de ``finrag.ingest.stats`` (T1.6) sobre un índice pequeño construido a mano. Sin red."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from finrag.contracts import LegalChunk, LegalDocument, Norma, UnitType
from finrag.ingest.catalog import load_catalog
from finrag.ingest.stats import DocVersion, generate_stats, nearest_rank_percentile, sha256_of

DORA_ID = "32022R2554"
URL = "https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa"


def _chunk(unit_id: str, index: int, total: int, tokens: int, text: str) -> LegalChunk:
    return LegalChunk(
        chunk_id=LegalChunk.make_chunk_id(DORA_ID, unit_id, index),
        doc_id=DORA_ID,
        norma=Norma.DORA,
        short_label="DORA",
        unit_type=UnitType.ARTICULO,
        unit_id=unit_id,
        article_id=f"{Norma.DORA.value}:{unit_id}",
        articulo=unit_id.removeprefix("art-"),
        text=text,
        sub_chunk_index=index,
        sub_chunk_total=total,
        token_count=tokens,
        content_hash=LegalChunk.hash_text(text),
        fecha_vigencia=date(2025, 1, 17),
        url_oficial=URL,
    )


def _write_jsonl(path: Path, records: list[dict[str, object] | LegalChunk]) -> None:
    lines = []
    for record in records:
        if isinstance(record, LegalChunk):
            lines.append(record.model_dump_json())
        else:
            lines.append(json.dumps(record, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_percentil_por_rango_mas_proximo() -> None:
    assert nearest_rank_percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50) == 5
    assert nearest_rank_percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert nearest_rank_percentile([7], 50) == 7
    assert nearest_rank_percentile([50, 100, 200, 300], 50) == 100
    assert nearest_rank_percentile([], 95) == 0


@pytest.fixture
def indice(tmp_path: Path) -> tuple[Path, Path]:
    """Un documento con dos unidades: art-1 (3 sub-chunks) y art-2 (1 chunk, sin subdividir)."""
    chunks_path = tmp_path / "chunks.jsonl"
    skipped_path = tmp_path / "skipped.jsonl"
    _write_jsonl(
        chunks_path,
        [
            _chunk("art-1", 0, 3, 100, "a uno"),
            _chunk("art-1", 1, 3, 200, "a dos"),
            _chunk("art-1", 2, 3, 300, "a tres"),
            _chunk("art-2", 0, 1, 50, "b uno"),
        ],
    )
    _write_jsonl(
        skipped_path,
        [
            {"doc_id": DORA_ID, "unit_id": "art-9", "reason": "derogada: (Suprimida)"},
            {"doc_id": DORA_ID, "unit_id": "anejo-i", "reason": "anexo excluido"},
        ],
    )
    return chunks_path, skipped_path


def _dora_only_catalog() -> list[LegalDocument]:
    return [d for d in load_catalog() if d.doc_id == DORA_ID]


def test_genera_stats_con_valores_exactos(tmp_path: Path, indice: tuple[Path, Path]) -> None:
    chunks_path, skipped_path = indice
    stats_path = tmp_path / "STATS.md"

    markdown = generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=stats_path,
        catalog=_dora_only_catalog(),
        versiones={
            DORA_ID: DocVersion(
                tipo="original", version_date=date(2022, 12, 27), fecha_vigencia=date(2025, 1, 17)
            )
        },
    )

    assert stats_path.read_text(encoding="utf-8") == markdown
    # Por norma: 2 unidades, 4 chunks, tokens [50,100,200,300] → p50=100, p95=300, max=300,
    # 1 de 2 unidades sub-chunkeada (50,0 %), 2 excluidas.
    assert "| DORA | 2 | 4 | 100 | 300 | 300 | 50,0 % | 2 |" in markdown
    assert "- **DORA** (`32022R2554`) — anexo excluido: 1" in markdown
    assert "- **DORA** (`32022R2554`) — derogada: (Suprimida): 1" in markdown
    assert "| Unidades excluidas | 2 |" in markdown
    assert "| Chunks | 4 |" in markdown
    assert "2025-01-17" in markdown
    assert "## Totales" in markdown
    assert "## Unidades por tipo" in markdown


def test_stats_incluye_sha256_del_indice(tmp_path: Path, indice: tuple[Path, Path]) -> None:
    chunks_path, skipped_path = indice
    stats_path = tmp_path / "STATS.md"

    generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=stats_path,
        catalog=_dora_only_catalog(),
        versiones={},
    )

    assert sha256_of(chunks_path) in stats_path.read_text(encoding="utf-8")


def test_stats_es_determinista(tmp_path: Path, indice: tuple[Path, Path]) -> None:
    chunks_path, skipped_path = indice
    catalogo = _dora_only_catalog()
    primero = generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=tmp_path / "a.md",
        catalog=catalogo,
        versiones={},
    )
    segundo = generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=tmp_path / "b.md",
        catalog=catalogo,
        versiones={},
    )
    assert primero == segundo


def test_documento_sin_chunks_no_rompe_el_informe(tmp_path: Path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    skipped_path = tmp_path / "skipped.jsonl"
    chunks_path.write_text("", encoding="utf-8")
    skipped_path.write_text("", encoding="utf-8")

    markdown = generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=tmp_path / "STATS.md",
        catalog=_dora_only_catalog(),
        versiones={},
    )

    assert "Ninguna unidad excluida." in markdown
    assert "| DORA | 0 | 0 | 0 | 0 | 0 | 0,0 % | 0 |" in markdown


def test_fecha_vigencia_ue_consolidado_y_columnas_stats(tmp_path: Path) -> None:
    """[P1-4] UE consolidado usa max(version_date, fecha_aplicacion) y STATS separa columnas."""
    from finrag.ingest.download import VersionType
    from finrag.ingest.pipeline import fecha_vigencia_for

    doc = _dora_only_catalog()[0]  # fecha_aplicacion = 2025-01-17
    assert (
        fecha_vigencia_for(doc, VersionType.CONSOLIDADO, date(2024, 1, 9)) == doc.fecha_aplicacion
    )
    assert fecha_vigencia_for(doc, VersionType.CONSOLIDADO, date(2026, 7, 27)) == date(2026, 7, 27)
    assert fecha_vigencia_for(doc, VersionType.ORIGINAL, date(2022, 12, 27)) == doc.fecha_aplicacion

    chunks_path = tmp_path / "chunks.jsonl"
    skipped_path = tmp_path / "skipped.jsonl"
    chunks_path.write_text("", encoding="utf-8")
    skipped_path.write_text("", encoding="utf-8")
    markdown = generate_stats(
        chunks_path=chunks_path,
        skipped_path=skipped_path,
        stats_path=tmp_path / "STATS.md",
        catalog=[doc],
        versiones={
            doc.doc_id: DocVersion(
                tipo="consolidado",
                version_date=date(2024, 1, 9),
                fecha_vigencia=date(2025, 1, 17),
            )
        },
    )
    assert "| Norma | doc_id | Tipo | Fecha de la versión | Vigencia indexada (máx.) |" in markdown
