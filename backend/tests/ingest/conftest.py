"""Corpus mínimo offline para los tests de la ingesta (CLI y estadísticas).

Un documento EUR-Lex (DORA, original) y uno BOE (Circular 2/2016, consolidado), copiados de los
fixtures de los parsers a un directorio temporal junto con un catálogo, un ``manifest.json`` y un
lockfile coherentes. Sin red: el contador de tokens es un sustituto determinista.
"""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml

from finrag.contracts import LegalDocument, Norma, SourceFormat, UnitType
from finrag.ingest.catalog import raw_document_path
from finrag.ingest.download import (
    IdentifierVerification,
    LockEntry,
    ManifestEntry,
    ManifestLock,
    RawManifest,
    VersionType,
)

PARSERS_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "parsers"


class WordTokenCounter:
    """Contador falso e determinista: un token por palabra."""

    def count(self, text: str) -> int:
        return len(text.split())


@dataclass(frozen=True)
class MiniCorpus:
    root: Path
    catalog: Path
    raw_dir: Path
    manifest: Path
    lock: Path
    processed: Path
    stats: Path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_documents() -> list[LegalDocument]:
    """Catálogo mínimo: primero el EUR-Lex y después el BOE (orden del catálogo)."""
    dora = LegalDocument(
        norma=Norma.DORA,
        doc_id="32022R2554",
        short_label="DORA",
        title=(
            "Reglamento (UE) 2022/2554 sobre la resiliencia operativa digital del sector financiero"
        ),
        issuer="Parlamento Europeo y Consejo de la UE",
        publication_date=date(2022, 12, 27),
        fecha_aplicacion=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
        source_url="https://publications.europa.eu/resource/celex/32022R2554",
        source_format=SourceFormat.EURLEX_HTML,
        prefer_consolidated=True,
        unit_type=UnitType.ARTICULO,
    )
    bde = LegalDocument(
        norma=Norma.BDE_CIRCULAR_2_2016,
        doc_id="BOE-A-2016-1238",
        short_label="Circular 2/2016",
        title="Circular 2/2016, del Banco de España, a entidades de crédito",
        issuer="Banco de España",
        publication_date=date(2016, 2, 10),
        fecha_aplicacion=date(2016, 2, 10),
        url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238",
        source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2016-1238",
        source_format=SourceFormat.BOE_XML,
        prefer_consolidated=False,
        unit_type=UnitType.NORMA,
    )
    return [dora, bde]


def _fixture_for(doc: LegalDocument) -> Path:
    if doc.source_format is SourceFormat.EURLEX_HTML:
        return PARSERS_FIXTURES / "eurlex_original_dora.html"
    return PARSERS_FIXTURES / "boe_consolidado_2_2016.xml"


def _version_for(doc: LegalDocument) -> tuple[VersionType, date]:
    if doc.source_format is SourceFormat.EURLEX_HTML:
        return VersionType.ORIGINAL, date(2022, 12, 27)
    return VersionType.CONSOLIDADO, date(2023, 12, 4)


@pytest.fixture
def mini_corpus(tmp_path: Path) -> MiniCorpus:
    """Catálogo, raw verificado, lockfile y directorios de salida en ``tmp_path``."""
    root = tmp_path
    raw_dir = root / "raw"
    raw_dir.mkdir()
    processed = root / "processed"
    stats = root / "docs" / "STATS.md"
    docs = build_documents()

    catalog = root / "catalog.yaml"
    catalog.write_text(
        yaml.safe_dump(
            {"documents": [d.model_dump(mode="json") for d in docs]},
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    manifest_entries: list[ManifestEntry] = []
    lock_entries: list[LockEntry] = []
    for doc in docs:
        source = _fixture_for(doc)
        target = raw_document_path(doc, raw_dir)
        shutil.copyfile(source, target)
        tipo, version_date = _version_for(doc)
        digest = _sha256(target)
        resolved = f"https://example.invalid/fixture/{doc.doc_id}"
        manifest_entries.append(
            ManifestEntry(
                doc_id=doc.doc_id,
                norma=doc.norma,
                resolved_url=resolved,
                tipo=tipo,
                version_date=version_date,
                downloaded_at=datetime(2026, 11, 30, tzinfo=UTC),
                sha256=digest,
                size_bytes=target.stat().st_size,
                http_status=200,
                file_path=str(target),
                verification=IdentifierVerification(
                    number_ok=True, act_type_ok=True, issuer_ok=True
                ),
            )
        )
        lock_entries.append(
            LockEntry(
                doc_id=doc.doc_id,
                resolved_url=resolved,
                tipo=tipo,
                version_date=version_date,
                sha256=digest,
            )
        )

    manifest = root / "raw" / "manifest.json"
    manifest.write_text(
        RawManifest(
            generated_at=datetime(2026, 11, 30, tzinfo=UTC), documents=manifest_entries
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    lock = root / "manifest.lock.json"
    lock.write_text(
        ManifestLock(documents=lock_entries).model_dump_json(indent=2), encoding="utf-8"
    )
    return MiniCorpus(
        root=root,
        catalog=catalog,
        raw_dir=raw_dir,
        manifest=manifest,
        lock=lock,
        processed=processed,
        stats=stats,
    )
