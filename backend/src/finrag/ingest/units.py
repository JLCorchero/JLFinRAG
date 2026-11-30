"""Tipos intermedios de la ingesta: salida común de los parsers EUR-Lex y BOE.

Los parsers (T1.2, T1.3) convierten un documento descargado en ``ParsedUnit``: una por unidad
estructural (artículo, Norma, considerando, anexo o disposición). El sub-chunker (T1.4) transforma
cada ``ParsedUnit`` en uno o varios ``LegalChunk`` (contrato público). Este módulo es interno a la
ingesta: no forma parte de la API ni del OpenAPI.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from finrag.contracts.legal import DocId, NonEmptyStr, Norma, OptionalStr, UnitType

UnitId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]


class ParsedParagraph(BaseModel):
    """Apartado (o párrafo sin numerar) de una unidad, con su texto literal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: OptionalStr = Field(
        default=None,
        description="Etiqueta normalizada: '1', '1 bis', 'a', '4.b'; None si no numera.",
    )
    text: NonEmptyStr


class ParsedUnit(BaseModel):
    """Unidad estructural parseada, antes de sub-chunkear."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_id: DocId
    norma: Norma
    unit_type: UnitType
    unit_id: UnitId = Field(
        description="p. ej. 'art-19', 'norma-5', 'norma-5-bis', 'cons-12', 'anx-iii'."
    )
    articulo: OptionalStr = Field(
        default=None,
        description="Número normalizado: '19', '5', '5 bis'. Obligatorio en articulo/norma.",
    )
    heading: OptionalStr = Field(default=None, description="Rúbrica de la unidad.")
    titulo: OptionalStr = None
    capitulo: OptionalStr = None
    seccion: OptionalStr = None
    paragraphs: list[ParsedParagraph] = Field(min_length=1)
    fecha_vigencia: date
    source_order: int = Field(
        ge=0, description="Posición de la unidad en el documento (orden estable)."
    )

    @property
    def text(self) -> str:
        """Texto literal completo de la unidad (apartados separados por línea en blanco)."""
        return "\n\n".join(p.text for p in self.paragraphs)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.unit_type in (UnitType.ARTICULO, UnitType.NORMA) and not self.articulo:
            raise ValueError("articulo es obligatorio en unidades articulo/norma")
        return self


class SkippedUnit(BaseModel):
    """Unidad que el parser descarta a propósito (derogada, anexo excluido, etc.), para el log."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit_id: NonEmptyStr
    reason: NonEmptyStr


class ParseResult(BaseModel):
    """Salida de un parser para un documento."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_id: DocId
    units: list[ParsedUnit]
    skipped: list[SkippedUnit] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [u.unit_id for u in self.units]
        if len(ids) != len(set(ids)):
            raise ValueError("unit_id duplicados en el resultado del parser")
        if any(u.doc_id != self.doc_id for u in self.units):
            raise ValueError("todas las unidades deben pertenecer al doc_id del resultado")
        orders = [u.source_order for u in self.units]
        if orders != sorted(orders):
            raise ValueError("las unidades deben ir en orden de aparición (source_order creciente)")
        return self
