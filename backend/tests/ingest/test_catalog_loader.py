"""Tests para la carga y validación del catálogo del corpus."""

from __future__ import annotations

from pathlib import Path

import pytest

from finrag.contracts import Norma, SourceFormat
from finrag.ingest.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogError,
    load_catalog,
    raw_document_path,
)


def test_load_official_catalog() -> None:
    """El catálogo oficial contiene los 10 documentos esperados y es válido."""
    docs = load_catalog(DEFAULT_CATALOG_PATH)
    assert len(docs) == 10
    assert len({d.doc_id for d in docs}) == 10
    assert len({d.norma for d in docs}) == 10
    by_norma = {d.norma: d for d in docs}
    assert by_norma[Norma.DORA].doc_id == "32022R2554"
    assert by_norma[Norma.BDE_CIRCULAR_5_2012].prefer_consolidated is False
    assert by_norma[Norma.BDE_CIRCULAR_1_2026].prefer_consolidated is False


def test_raw_document_path_extensions(tmp_path: Path) -> None:
    """Construye las rutas locales con la extensión adecuada según el formato."""
    docs = {d.norma: d for d in load_catalog(DEFAULT_CATALOG_PATH)}
    assert raw_document_path(docs[Norma.DORA], tmp_path) == tmp_path / "32022R2554.html"
    assert (
        raw_document_path(docs[Norma.BDE_CIRCULAR_5_2012], tmp_path)
        == tmp_path / "BOE-A-2012-9058.xml"
    )

    pdf_doc = docs[Norma.DORA].model_copy(update={"source_format": SourceFormat.PDF})
    assert raw_document_path(pdf_doc, tmp_path) == tmp_path / "32022R2554.pdf"


def test_load_catalog_missing_file(tmp_path: Path) -> None:
    """Falla con CatalogError si el fichero no existe."""
    with pytest.raises(CatalogError, match="No se encuentra"):
        load_catalog(tmp_path / "inexistente.yaml")


def test_load_catalog_invalid_yaml_and_schema(tmp_path: Path) -> None:
    """Falla con CatalogError ante YAML inválido, duplicados o esquema incorrecto."""
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("documents: [unclosed", encoding="utf-8")
    with pytest.raises(CatalogError, match="YAML inválido"):
        load_catalog(bad_yaml)

    empty_docs = tmp_path / "empty.yaml"
    empty_docs.write_text("documents: []\n", encoding="utf-8")
    with pytest.raises(CatalogError, match="no contiene ningún documento"):
        load_catalog(empty_docs)

    dup_yaml = tmp_path / "dup.yaml"
    dup_yaml.write_text(
        """
documents:
  - norma: DORA
    doc_id: 32022R2554
    short_label: DORA
    title: Reglamento (UE) 2022/2554
    issuer: Parlamento Europeo y Consejo de la UE
    publication_date: 2022-12-27
    fecha_aplicacion: 2025-01-17
    url_oficial: https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
    source_url: https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32022R2554
    source_format: eurlex_html
    unit_type: articulo
  - norma: DORA
    doc_id: 32022R2554
    short_label: DORA
    title: Reglamento (UE) 2022/2554
    issuer: Parlamento Europeo y Consejo de la UE
    publication_date: 2022-12-27
    fecha_aplicacion: 2025-01-17
    url_oficial: https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
    source_url: https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32022R2554
    source_format: eurlex_html
    unit_type: articulo
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="Norma duplicada"):
        load_catalog(dup_yaml)
