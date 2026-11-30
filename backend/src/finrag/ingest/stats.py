"""Estadísticas del corpus procesado: genera ``docs/corpus/STATS.md`` (en español).

Lee ``chunks.jsonl`` y ``skipped.jsonl`` (salidas de ``parse``) y produce, por norma: unidades por
tipo, nº de chunks, tokens p50/p95/max, % de unidades sub-chunkeadas, unidades excluidas y motivos;
además de los totales, el ``sha256`` de ``chunks.jsonl`` y la versión de cada documento.

El fichero no contiene marcas de tiempo: dos ejecuciones sobre el mismo índice dan el mismo
Markdown byte a byte.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from finrag.contracts import LegalChunk, LegalDocument, UnitType

UNIT_TYPE_ORDER: tuple[UnitType, ...] = (
    UnitType.ARTICULO,
    UnitType.NORMA,
    UnitType.CONSIDERANDO,
    UnitType.ANEXO,
    UnitType.DISPOSICION,
)


@dataclass(frozen=True)
class DocVersion:
    """Versión descargada de un documento y fecha de vigencia que se indexa."""

    tipo: str
    version_date: date
    fecha_vigencia: date


@dataclass
class _UnitInfo:
    unit_type: UnitType
    sub_chunk_total: int


@dataclass
class _DocStats:
    doc: LegalDocument
    version: DocVersion | None
    units: dict[str, _UnitInfo]
    tokens: list[int]
    chunk_count: int = 0
    skipped_reasons: Counter[str] = field(default_factory=Counter)

    @property
    def skipped_total(self) -> int:
        return sum(self.skipped_reasons.values())


def nearest_rank_percentile(values: Sequence[int], percentile: float) -> int:
    """Percentil por rango más próximo (determinista, sin interpolación). Lista vacía → 0."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = math.ceil(percentile / 100 * len(ordered))
    return ordered[min(max(rank, 1), len(ordered)) - 1]


def sha256_of(path: Path) -> str:
    """SHA-256 de un fichero (lectura completa en bloques)."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def _fmt_pct(part: int, whole: int) -> str:
    if whole == 0:
        return "0,0 %"
    return f"{part / whole * 100:.1f} %".replace(".", ",")


def _read_chunks(path: Path) -> list[LegalChunk]:
    chunks: list[LegalChunk] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                chunks.append(LegalChunk.model_validate_json(line))
    return chunks


def _read_skipped(path: Path) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    if not path.exists():
        return records
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(json.loads(line))
    return records


def _collect(
    catalog: Sequence[LegalDocument],
    chunks: Sequence[LegalChunk],
    skipped: Sequence[Mapping[str, str]],
    versiones: Mapping[str, DocVersion],
) -> list[_DocStats]:
    by_doc: dict[str, _DocStats] = {
        doc.doc_id: _DocStats(
            doc=doc,
            version=versiones.get(doc.doc_id),
            units={},
            tokens=[],
        )
        for doc in catalog
    }
    for chunk in chunks:
        stats = by_doc[chunk.doc_id]
        stats.chunk_count += 1
        stats.tokens.append(chunk.token_count)
        stats.units.setdefault(
            chunk.unit_id,
            _UnitInfo(unit_type=chunk.unit_type, sub_chunk_total=chunk.sub_chunk_total),
        )
    for record in skipped:
        by_doc[record["doc_id"]].skipped_reasons[record["reason"]] += 1
    return list(by_doc.values())


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join(":---" if i < 2 else "---:" for i in range(len(headers))) + "|")
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return lines


def render_stats(
    stats_docs: Sequence[_DocStats],
    *,
    chunks_sha256: str,
    chunks_total: int,
) -> str:
    """Construye el Markdown de ``STATS.md`` a partir de las estadísticas agregadas."""
    all_tokens = [t for s in stats_docs for t in s.tokens]
    all_units = {(s.doc.doc_id, uid): info for s in stats_docs for uid, info in s.units.items()}
    total_units = len(all_units)
    total_sub = sum(1 for info in all_units.values() if info.sub_chunk_total > 1)
    total_skipped = sum(s.skipped_total for s in stats_docs)

    out: list[str] = [
        "# Estadísticas del corpus FinRAG",
        "",
        "> Fichero **generado** por `finrag.ingest` (`make ingest-parse`). No editar a mano.",
        "",
        "## Totales",
        "",
        *_md_table(
            ["Métrica", "Valor"],
            [
                ["Documentos", str(len(stats_docs))],
                ["Unidades estructurales", str(total_units)],
                ["Chunks", str(chunks_total)],
                ["Tokens p50 / p95 / max", _token_summary(all_tokens)],
                ["Unidades sub-chunkeadas", f"{total_sub} ({_fmt_pct(total_sub, total_units)})"],
                ["Unidades excluidas", str(total_skipped)],
                ["sha256 de `chunks.jsonl`", f"`{chunks_sha256}`"],
            ],
        ),
        "",
        "## Documentos y versiones",
        "",
        *_md_table(
            ["Norma", "doc_id", "Tipo", "Fecha de la versión", "Vigencia indexada (máx.)"],
            [
                [
                    s.doc.norma.value,
                    f"`{s.doc.doc_id}`",
                    s.version.tipo if s.version else "—",
                    s.version.version_date.isoformat() if s.version else "—",
                    s.version.fecha_vigencia.isoformat() if s.version else "—",
                ]
                for s in stats_docs
            ],
        ),
        "",
        "## Por norma",
        "",
        *_md_table(
            [
                "Norma",
                "Unidades",
                "Chunks",
                "Tokens p50",
                "Tokens p95",
                "Tokens max",
                "% sub-chunkeadas",
                "Excluidas",
            ],
            [_norma_row(s) for s in stats_docs],
        ),
        "",
        "## Unidades por tipo",
        "",
        *_md_table(
            ["Norma", *[t.value for t in UNIT_TYPE_ORDER], "Total"],
            [_unit_type_row(s) for s in stats_docs],
        ),
        "",
        "## Unidades excluidas y motivos",
        "",
    ]
    excluded_lines = [
        f"- **{s.doc.norma.value}** (`{s.doc.doc_id}`) — {reason}: {count}"
        for s in stats_docs
        for reason, count in sorted(s.skipped_reasons.items())
    ]
    out.extend(excluded_lines or ["Ninguna unidad excluida."])
    out.append("")
    return "\n".join(out)


def _token_summary(tokens: Sequence[int]) -> str:
    if not tokens:
        return "—"
    return (
        f"{nearest_rank_percentile(tokens, 50)} / "
        f"{nearest_rank_percentile(tokens, 95)} / {max(tokens)}"
    )


def _norma_row(stats: _DocStats) -> list[str]:
    sub = sum(1 for info in stats.units.values() if info.sub_chunk_total > 1)
    return [
        stats.doc.norma.value,
        str(len(stats.units)),
        str(stats.chunk_count),
        str(nearest_rank_percentile(stats.tokens, 50)),
        str(nearest_rank_percentile(stats.tokens, 95)),
        str(max(stats.tokens, default=0)),
        _fmt_pct(sub, len(stats.units)),
        str(stats.skipped_total),
    ]


def _unit_type_row(stats: _DocStats) -> list[str]:
    counts: Counter[UnitType] = Counter(info.unit_type for info in stats.units.values())
    return [
        stats.doc.norma.value,
        *[str(counts.get(t, 0)) for t in UNIT_TYPE_ORDER],
        str(len(stats.units)),
    ]


def generate_stats(
    *,
    chunks_path: Path,
    skipped_path: Path,
    stats_path: Path,
    catalog: Sequence[LegalDocument],
    versiones: Mapping[str, DocVersion],
) -> str:
    """Lee el índice procesado, escribe ``stats_path`` y devuelve el Markdown generado."""
    chunks = _read_chunks(chunks_path)
    skipped = _read_skipped(skipped_path)
    stats_docs = _collect(catalog, chunks, skipped, versiones)
    markdown = render_stats(
        stats_docs,
        chunks_sha256=sha256_of(chunks_path),
        chunks_total=len(chunks),
    )
    stats_path.parent.mkdir(parents=True, exist_ok=True)
    stats_path.write_text(markdown, encoding="utf-8", newline="\n")
    return markdown


__all__ = [
    "DocVersion",
    "generate_stats",
    "nearest_rank_percentile",
    "render_stats",
    "sha256_of",
]
