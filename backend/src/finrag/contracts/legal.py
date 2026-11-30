"""Contratos del corpus legal: entradas del catálogo y fragmentos estructurales.

Un ``LegalChunk`` es la unidad atómica recuperable. Pertenece siempre a una única
unidad estructural de un texto legal (artículo, "norma" del BdE, considerando, anexo...)
y lleva su jerarquía completa para poder renderizar y verificar la cita sin re-parsear.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

# CELEX de reglamentos/directivas/decisiones UE (sector 3), p. ej. 32022R2554.
CELEX_PATTERN = r"^3\d{4}[RLD]\d{4}$"
# Identificador BOE, p. ej. BOE-A-2017-14334.
BOE_PATTERN = r"^BOE-A-\d{4}-\d{1,6}$"
DOC_ID_PATTERN = rf"(?:{CELEX_PATTERN[1:-1]})|(?:{BOE_PATTERN[1:-1]})"

DocId = Annotated[str, StringConstraints(pattern=rf"^(?:{DOC_ID_PATTERN})$")]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]
# Opcional, pero si viene no puede ser vacío ni solo espacios.
OptionalStr = NonEmptyStr | None


class Norma(StrEnum):
    """Código corto de cada instrumento normativo del catálogo."""

    AI_ACT = "AI_ACT"
    DORA = "DORA"
    MICA = "MICA"
    DORA_RTS_ICT_RISK = "DORA_RTS_ICT_RISK"
    DORA_RTS_INCIDENTS = "DORA_RTS_INCIDENTS"
    DORA_RTS_ICT_CONTRACTS = "DORA_RTS_ICT_CONTRACTS"
    MICA_RTS_CASP_AUTH = "MICA_RTS_CASP_AUTH"
    BDE_CIRCULAR_2_2016 = "BDE_CIRCULAR_2_2016"
    BDE_CIRCULAR_4_2017 = "BDE_CIRCULAR_4_2017"
    BDE_CIRCULAR_1_2026 = "BDE_CIRCULAR_1_2026"


class SourceFormat(StrEnum):
    EURLEX_HTML = "eurlex_html"
    BOE_XML = "boe_xml"
    PDF = "pdf"  # solo como último recurso (AGENTS.md §1.2)


class UnitType(StrEnum):
    """Tipo de unidad estructural. Las circulares del BdE usan "Norma" en vez de "Artículo"."""

    ARTICULO = "articulo"
    NORMA = "norma"
    CONSIDERANDO = "considerando"
    ANEXO = "anexo"
    DISPOSICION = "disposicion"


class LegalDocument(BaseModel):
    """Una entrada del catálogo oficial del corpus (``docs/corpus/catalog.yaml``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    norma: Norma
    doc_id: DocId
    short_label: NonEmptyStr = Field(description="Etiqueta usada en las citas, p. ej. 'DORA'.")
    title: NonEmptyStr
    issuer: NonEmptyStr
    publication_date: date
    url_oficial: HttpUrl
    source_url: HttpUrl = Field(description="Fuente legible por máquina que se descarga.")
    source_format: SourceFormat
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")] = "es"
    unit_type: UnitType = Field(description="Unidad vinculante principal (articulo / norma).")

    @model_validator(mode="after")
    def _doc_id_matches_format(self) -> Self:
        is_celex = re.fullmatch(CELEX_PATTERN, self.doc_id) is not None
        if self.source_format is SourceFormat.EURLEX_HTML and not is_celex:
            raise ValueError("las fuentes EUR-Lex requieren un doc_id CELEX")
        if self.source_format is SourceFormat.BOE_XML and is_celex:
            raise ValueError("las fuentes BOE requieren un doc_id BOE-A")
        return self


class LegalChunk(BaseModel):
    """Fragmento recuperable ligado a una única unidad estructural (nunca cruza artículos)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: NonEmptyStr = Field(description="Determinista: '{doc_id}:{unit_id}:{sub_index}'.")
    doc_id: DocId
    norma: Norma
    short_label: NonEmptyStr
    unit_type: UnitType
    unit_id: NonEmptyStr = Field(
        description="Clave de la unidad padre, p. ej. 'art-19', 'norma-5', 'cons-12'."
    )
    article_id: NonEmptyStr = Field(description="Clave global del padre: '{norma}:{unit_id}'.")

    titulo: OptionalStr = None
    capitulo: OptionalStr = None
    seccion: OptionalStr = None
    articulo: OptionalStr = Field(
        default=None, description="Número de artículo/norma, p. ej. '19'."
    )
    apartado: OptionalStr = Field(default=None, description="Apartado, p. ej. '4' o '4.b'.")
    heading: OptionalStr = Field(default=None, description="Rúbrica (título) del artículo.")

    text: NonEmptyStr
    sub_chunk_index: int = Field(ge=0)
    sub_chunk_total: int = Field(ge=1)
    token_count: int = Field(ge=1)
    content_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

    fecha_vigencia: date
    url_oficial: HttpUrl
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")] = "es"

    @staticmethod
    def make_chunk_id(doc_id: str, unit_id: str, sub_chunk_index: int) -> str:
        return f"{doc_id}:{unit_id}:{sub_chunk_index}"

    @staticmethod
    def hash_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.sub_chunk_index >= self.sub_chunk_total:
            raise ValueError("sub_chunk_index debe ser < sub_chunk_total")
        expected_id = self.make_chunk_id(self.doc_id, self.unit_id, self.sub_chunk_index)
        if self.chunk_id != expected_id:
            raise ValueError(f"chunk_id debe ser '{expected_id}'")
        if self.article_id != f"{self.norma.value}:{self.unit_id}":
            raise ValueError("article_id debe ser '{norma}:{unit_id}'")
        if self.content_hash != self.hash_text(self.text):
            raise ValueError("content_hash no coincide con sha256(text)")
        if self.unit_type in (UnitType.ARTICULO, UnitType.NORMA) and not self.articulo:
            raise ValueError("articulo es obligatorio en unidades articulo/norma")
        return self

    @property
    def citation_label(self) -> str:
        """Etiqueta que la UI muestra inline, p. ej. 'DORA · Art. 19.4'."""
        prefix = {
            UnitType.ARTICULO: "Art.",
            UnitType.NORMA: "Norma",
            UnitType.CONSIDERANDO: "Cdo.",
            UnitType.ANEXO: "Anexo",
            UnitType.DISPOSICION: "Disp.",
        }[self.unit_type]
        number = self.articulo or self.unit_id
        suffix = f".{self.apartado}" if self.apartado else ""
        return f"{self.short_label} · {prefix} {number}{suffix}"
