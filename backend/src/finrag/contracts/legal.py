"""Legal corpus contracts: catalogue entries and structural chunks.

A ``LegalChunk`` is the atomic retrievable unit. It always belongs to exactly one
structural unit of a legal text (article, BdE "norma", recital, annex...) and carries
its full hierarchy so a citation can be rendered and verified without re-parsing.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

# CELEX for EU regulations/directives/decisions (sector 3), e.g. 32022R2554.
CELEX_PATTERN = r"^3\d{4}[RLD]\d{4}$"
# BOE identifier, e.g. BOE-A-2017-14334.
BOE_PATTERN = r"^BOE-A-\d{4}-\d{1,6}$"
DOC_ID_PATTERN = rf"(?:{CELEX_PATTERN[1:-1]})|(?:{BOE_PATTERN[1:-1]})"

DocId = Annotated[str, StringConstraints(pattern=rf"^(?:{DOC_ID_PATTERN})$")]
NonEmptyStr = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


class Norma(StrEnum):
    """Short code of each catalogued legal instrument (used in citation labels)."""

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
    PDF = "pdf"  # last-resort fallback only (AGENTS.md §1.2)


class UnitType(StrEnum):
    """Kind of structural unit. BdE circulars use "Norma" instead of "Artículo"."""

    ARTICULO = "articulo"
    NORMA = "norma"
    CONSIDERANDO = "considerando"
    ANEXO = "anexo"
    DISPOSICION = "disposicion"


class LegalDocument(BaseModel):
    """One entry of the official corpus catalogue (``docs/corpus/catalog.yaml``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    norma: Norma
    doc_id: DocId
    short_label: NonEmptyStr = Field(description="Label used in citations, e.g. 'DORA'.")
    title: NonEmptyStr
    issuer: NonEmptyStr
    publication_date: date
    url_oficial: HttpUrl
    source_url: HttpUrl = Field(description="Machine-readable source actually downloaded.")
    source_format: SourceFormat
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")] = "es"
    unit_type: UnitType = Field(description="Primary binding unit (articulo / norma).")

    @model_validator(mode="after")
    def _doc_id_matches_format(self) -> Self:
        is_celex = re.fullmatch(CELEX_PATTERN, self.doc_id) is not None
        if self.source_format is SourceFormat.EURLEX_HTML and not is_celex:
            raise ValueError("EUR-Lex sources require a CELEX doc_id")
        if self.source_format is SourceFormat.BOE_XML and is_celex:
            raise ValueError("BOE sources require a BOE-A doc_id")
        return self


class LegalChunk(BaseModel):
    """Retrievable chunk bound to a single structural unit (never crosses articles)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: NonEmptyStr = Field(description="Deterministic: '{doc_id}:{unit_id}:{sub_index}'.")
    doc_id: DocId
    norma: Norma
    short_label: NonEmptyStr
    unit_type: UnitType
    unit_id: NonEmptyStr = Field(
        description="Parent unit key, e.g. 'art-19', 'norma-5', 'cons-12'."
    )
    article_id: NonEmptyStr = Field(description="Global parent key: '{norma}:{unit_id}'.")

    titulo: str | None = None
    capitulo: str | None = None
    seccion: str | None = None
    articulo: str | None = Field(default=None, description="Article/norma number, e.g. '19'.")
    apartado: str | None = Field(default=None, description="Paragraph, e.g. '4' or '4.b'.")
    heading: str | None = Field(default=None, description="Article heading/title text.")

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
            raise ValueError("sub_chunk_index must be < sub_chunk_total")
        expected_id = self.make_chunk_id(self.doc_id, self.unit_id, self.sub_chunk_index)
        if self.chunk_id != expected_id:
            raise ValueError(f"chunk_id must be '{expected_id}'")
        if self.article_id != f"{self.norma.value}:{self.unit_id}":
            raise ValueError("article_id must be '{norma}:{unit_id}'")
        if self.content_hash != self.hash_text(self.text):
            raise ValueError("content_hash does not match sha256(text)")
        if self.unit_type in (UnitType.ARTICULO, UnitType.NORMA) and not self.articulo:
            raise ValueError("articulo is required for articulo/norma units")
        return self

    @property
    def citation_label(self) -> str:
        """Human label rendered inline in the UI, e.g. 'DORA · Art. 19.4'."""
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
