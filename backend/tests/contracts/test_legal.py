"""Tests unitarios para ``finrag.contracts.legal``."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from finrag.contracts.legal import LegalChunk, LegalDocument, Norma, SourceFormat, UnitType

from .factories import make_chunk, make_document


def test_valid_chunk_builds_and_citation_labels() -> None:
    """Comprueba la construcción válida de fragmentos y el formato de ``citation_label``."""
    chunk_with_apartado = make_chunk()
    assert chunk_with_apartado.citation_label == "DORA · Art. 19.4"

    chunk_without_apartado = make_chunk(apartado=None)
    assert chunk_without_apartado.citation_label == "DORA · Art. 19"

    norma_chunk = make_chunk(
        doc_id="BOE-A-2016-1238",
        norma=Norma.BDE_CIRCULAR_2_2016,
        short_label="CBE 2/2016",
        unit_type=UnitType.NORMA,
        unit_id="norma-5",
        articulo="5",
        apartado=None,
        url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238",
    )
    assert norma_chunk.citation_label == "CBE 2/2016 · Norma 5"

    recital_chunk = make_chunk(
        unit_type=UnitType.CONSIDERANDO,
        unit_id="cons-12",
        articulo=None,
        apartado=None,
    )
    assert recital_chunk.citation_label == "DORA · Cdo. cons-12"


def test_chunk_rejects_chunk_id_mismatch() -> None:
    """Rechaza un ``chunk_id`` incoherente con ``doc_id:unit_id:sub_chunk_index``."""
    with pytest.raises(ValidationError) as exc_info:
        make_chunk(chunk_id="32022R2554:art-99:0")
    assert exc_info.value.errors()[0]["type"] == "value_error"


def test_chunk_rejects_article_id_mismatch() -> None:
    """Rechaza un ``article_id`` incoherente con ``norma:unit_id``."""
    with pytest.raises(ValidationError) as exc_info:
        make_chunk(article_id="MICA:art-19")
    assert exc_info.value.errors()[0]["type"] == "value_error"


def test_chunk_rejects_content_hash_mismatch() -> None:
    """Rechaza un ``content_hash`` que no coincide con el SHA-256 de ``text``."""
    with pytest.raises(ValidationError) as exc_info:
        make_chunk(content_hash="0" * 64)
    assert exc_info.value.errors()[0]["type"] == "value_error"


@pytest.mark.parametrize(
    ("sub_index", "sub_total"),
    [(1, 1), (2, 2), (3, 2)],
    ids=["indice_igual_total_1", "indice_igual_total_2", "indice_mayor_que_total"],
)
def test_chunk_rejects_sub_chunk_index_ge_total(sub_index: int, sub_total: int) -> None:
    """Rechaza índices de subfragmento iguales o superiores al total."""
    with pytest.raises(ValidationError):
        make_chunk(sub_chunk_index=sub_index, sub_chunk_total=sub_total)


@pytest.mark.parametrize(
    "unit_type",
    [UnitType.ARTICULO, UnitType.NORMA],
    ids=["articulo", "norma"],
)
@pytest.mark.parametrize(
    "bad_articulo",
    [None, "", "   "],
    ids=["nulo", "vacio", "solo_espacios"],
)
def test_chunk_rejects_missing_articulo_for_articulo_and_norma(
    unit_type: UnitType, bad_articulo: str | None
) -> None:
    """Exige el campo ``articulo`` no vacío en unidades ``articulo`` y ``norma``."""
    with pytest.raises(ValidationError):
        make_chunk(unit_type=unit_type, articulo=bad_articulo)


@pytest.mark.parametrize(
    "field_name",
    ["titulo", "capitulo", "seccion", "articulo", "apartado", "heading"],
    ids=["titulo", "capitulo", "seccion", "articulo", "apartado", "heading"],
)
@pytest.mark.parametrize(
    "blank_value",
    ["", "   "],
    ids=["vacio", "solo_espacios"],
)
def test_chunk_optional_text_fields_reject_blank_strings(field_name: str, blank_value: str) -> None:
    """Rechaza cadenas vacías o de solo espacios en campos opcionales de ``LegalChunk``."""
    kwargs: dict[str, object] = {
        "unit_type": UnitType.CONSIDERANDO,
        "unit_id": "cons-12",
        "articulo": None,
        "apartado": None,
        field_name: blank_value,
    }
    with pytest.raises(ValidationError) as exc_info:
        make_chunk(**kwargs)
    assert exc_info.value.errors()[0]["loc"] == (field_name,)


@pytest.mark.parametrize(
    "bad_doc_id",
    [
        "32024X1689",
        "22024R1689",
        "32024R168",
        "BOE-B-2017-1",
        "BOE-A-2017-1234567",
        "INVALID",
    ],
    ids=[
        "celex_tipo_invalido",
        "celex_sector_invalido",
        "celex_corto",
        "boe_seccion_b",
        "boe_numero_largo",
        "formato_desconocido",
    ],
)
def test_invalid_doc_id_rejected(bad_doc_id: str) -> None:
    """Rechaza identificadores ``doc_id`` que no siguen el patrón CELEX o BOE-A."""
    with pytest.raises(ValidationError) as chunk_exc:
        make_chunk(doc_id=bad_doc_id)
    assert chunk_exc.value.errors()[0]["loc"] == ("doc_id",)

    with pytest.raises(ValidationError) as doc_exc:
        make_document(doc_id=bad_doc_id, source_format=SourceFormat.PDF)
    assert doc_exc.value.errors()[0]["loc"] == ("doc_id",)


def test_legal_models_reject_extra_fields() -> None:
    """Comprueba que ``extra='forbid'`` rechaza campos no declarados."""
    chunk_data = make_chunk().model_dump()
    chunk_data["unexpected"] = "nope"
    with pytest.raises(ValidationError) as chunk_exc:
        LegalChunk(**chunk_data)
    assert chunk_exc.value.errors()[0]["type"] == "extra_forbidden"

    doc_data = make_document().model_dump()
    doc_data["unexpected"] = "nope"
    with pytest.raises(ValidationError) as doc_exc:
        LegalDocument(**doc_data)
    assert doc_exc.value.errors()[0]["type"] == "extra_forbidden"


def test_legal_models_are_frozen() -> None:
    """Comprueba que ``LegalChunk`` y ``LegalDocument`` son inmutables (``frozen=True``)."""
    chunk = make_chunk()
    with pytest.raises(ValidationError) as chunk_exc:
        chunk.text = "mutated"  # type: ignore[misc]
    assert chunk_exc.value.errors()[0]["type"] == "frozen_instance"

    doc = make_document()
    with pytest.raises(ValidationError) as doc_exc:
        doc.title = "mutated"  # type: ignore[misc]
    assert doc_exc.value.errors()[0]["type"] == "frozen_instance"


def test_legal_document_doc_id_and_format_compatibility() -> None:
    """Valida la correspondencia entre ``doc_id`` (CELEX/BOE) y ``source_format``."""
    with pytest.raises(ValidationError):
        make_document(
            doc_id="32022R2554",
            source_format=SourceFormat.BOE_XML,
        )

    with pytest.raises(ValidationError):
        make_document(
            norma=Norma.BDE_CIRCULAR_4_2017,
            doc_id="BOE-A-2017-14334",
            short_label="CBE 4/2017",
            publication_date=date(2017, 12, 6),
            url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2017-14334",
            source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2017-14334/texto",
            source_format=SourceFormat.EURLEX_HTML,
            unit_type=UnitType.NORMA,
        )

    boe_doc = make_document(
        norma=Norma.BDE_CIRCULAR_4_2017,
        doc_id="BOE-A-2017-14334",
        short_label="CBE 4/2017",
        publication_date=date(2017, 12, 6),
        url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2017-14334",
        source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2017-14334/texto",
        source_format=SourceFormat.BOE_XML,
        unit_type=UnitType.NORMA,
    )
    assert boe_doc.source_format is SourceFormat.BOE_XML
