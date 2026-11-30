"""Carga y validación del catálogo oficial del corpus (``docs/corpus/catalog.yaml``)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from finrag.contracts import LegalDocument, SourceFormat

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CATALOG_PATH = REPO_ROOT / "docs" / "corpus" / "catalog.yaml"

_FORMAT_EXTENSIONS: dict[SourceFormat, str] = {
    SourceFormat.EURLEX_HTML: ".html",
    SourceFormat.BOE_XML: ".xml",
    SourceFormat.PDF: ".pdf",
}


class CatalogError(ValueError):
    """Error al cargar o validar el catálogo del corpus."""


def load_catalog(path: Path = DEFAULT_CATALOG_PATH) -> list[LegalDocument]:
    """Carga y valida ``catalog.yaml`` devolviendo la lista de ``LegalDocument``.

    Comprueba además que no existan ``norma`` ni ``doc_id`` duplicados.
    """
    if not path.exists():
        raise CatalogError(f"No se encuentra el catálogo en '{path}'.")

    try:
        raw_data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CatalogError(f"YAML inválido en '{path}': {exc}") from exc

    if not isinstance(raw_data, dict) or not isinstance(raw_data.get("documents"), list):
        raise CatalogError(
            f"El catálogo '{path}' debe ser un mapeo con la clave 'documents' como lista."
        )

    documents: list[LegalDocument] = []
    seen_normas: set[str] = set()
    seen_doc_ids: set[str] = set()

    for idx, entry in enumerate(raw_data["documents"]):
        try:
            doc = LegalDocument.model_validate(entry)
        except ValidationError as exc:
            raise CatalogError(
                f"Entrada #{idx + 1} inválida en el catálogo '{path}': {exc}"
            ) from exc

        if doc.norma.value in seen_normas:
            raise CatalogError(f"Norma duplicada en el catálogo: '{doc.norma.value}'.")
        if doc.doc_id in seen_doc_ids:
            raise CatalogError(f"doc_id duplicado en el catálogo: '{doc.doc_id}'.")

        seen_normas.add(doc.norma.value)
        seen_doc_ids.add(doc.doc_id)
        documents.append(doc)

    if not documents:
        raise CatalogError(f"El catálogo '{path}' no contiene ningún documento.")

    return documents


def raw_document_path(doc: LegalDocument, raw_dir: Path) -> Path:
    """Construye la ruta local de almacenamiento en bruto ``{raw_dir}/{doc_id}.{html|xml|pdf}``."""
    extension = _FORMAT_EXTENSIONS[doc.source_format]
    return raw_dir / f"{doc.doc_id}{extension}"
