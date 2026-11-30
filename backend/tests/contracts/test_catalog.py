"""Tests de validación del catálogo oficial del corpus (``docs/corpus/catalog.yaml``)."""

from __future__ import annotations

from pathlib import Path

import yaml

from finrag.contracts.legal import LegalDocument, Norma, SourceFormat

CATALOG_PATH = Path(__file__).resolve().parents[3] / "docs" / "corpus" / "catalog.yaml"


def _load_catalog_documents() -> list[LegalDocument]:
    """Carga y valida cada entrada del catálogo YAML como ``LegalDocument``."""
    raw = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    entries = raw.get("documents")
    assert isinstance(entries, list)
    return [LegalDocument(**entry) for entry in entries]


def test_catalog_exists_and_validates_all_ten_documents() -> None:
    """Verifica que el catálogo existe y contiene exactamente 10 documentos válidos."""
    assert CATALOG_PATH.is_file(), f"No se encontró el catálogo en {CATALOG_PATH}"
    docs = _load_catalog_documents()
    assert len(docs) == 10


def test_catalog_has_unique_ids_and_exact_norma_coverage() -> None:
    """Verifica unicidad de ``doc_id`` y ``norma``, y cobertura exacta del enum ``Norma``."""
    docs = _load_catalog_documents()

    doc_ids = [d.doc_id for d in docs]
    assert len(doc_ids) == len(set(doc_ids))

    normas = [d.norma for d in docs]
    assert len(normas) == len(set(normas))
    assert set(normas) == set(Norma)


def test_catalog_source_urls_match_identifiers_and_spanish_edition() -> None:
    """Comprueba que las URLs de origen incluyen el identificador y apuntan a Cellar en UE."""
    docs = _load_catalog_documents()

    for doc in docs:
        source_url = str(doc.source_url)
        if doc.source_format is SourceFormat.EURLEX_HTML:
            assert doc.doc_id in source_url
            assert "publications.europa.eu/resource/celex/" in source_url
        elif doc.source_format is SourceFormat.BOE_XML:
            assert doc.doc_id in source_url


def test_catalog_fecha_aplicacion_not_before_publication_date() -> None:
    """Comprueba que ``fecha_aplicacion >= publication_date`` en cada documento del catálogo."""
    docs = _load_catalog_documents()
    for doc in docs:
        assert doc.fecha_aplicacion >= doc.publication_date, (
            f"{doc.norma.value}: fecha_aplicacion ({doc.fecha_aplicacion}) "
            f"< publication_date ({doc.publication_date})"
        )
