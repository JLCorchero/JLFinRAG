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
        heading=None,
    )
    assert recital_chunk.citation_label == "DORA · Cdo. 12"

    annex_chunk = make_chunk(
        unit_type=UnitType.ANEXO,
        unit_id="anx-i",
        articulo=None,
        apartado=None,
        heading="Anexo técnico",
    )
    assert annex_chunk.citation_label == "DORA · Anexo I"

    ria_annex_chunk = make_chunk(
        doc_id="32024R1689",
        norma=Norma.AI_ACT,
        short_label="RIA",
        unit_type=UnitType.ANEXO,
        unit_id="anx-iii",
        titulo=None,
        capitulo=None,
        seccion=None,
        articulo=None,
        apartado=None,
        heading="Sistemas de IA de alto riesgo",
    )
    assert ria_annex_chunk.citation_label == "RIA · Anexo III"
    assert "Anexo III" in ria_annex_chunk.embedding_text
    assert "Sistemas de IA de alto riesgo" in ria_annex_chunk.embedding_text

    # ``citation_label`` es @computed_field: aparece en model_dump() y esquema de serialización.
    dumped = recital_chunk.model_dump()
    assert dumped["citation_label"] == "DORA · Cdo. 12"
    ser_schema = LegalChunk.model_json_schema(mode="serialization")
    assert "citation_label" in ser_schema["properties"]


def test_chunk_embedding_text_and_hash_text() -> None:
    """Comprueba ``embedding_text`` (no serializado ni hasheado) y ``hash_text`` con strip."""
    chunk = make_chunk()
    expected_header = (
        "DORA · Título III · Capítulo III · Art. 19 · "
        "Notificación de incidentes graves relacionados con las TIC"
    )
    assert chunk.embedding_text == f"{expected_header}\n\n{chunk.text}"
    assert "embedding_text" not in chunk.model_dump()
    assert chunk.content_hash == LegalChunk.hash_text(f"  {chunk.text}\n")
    assert chunk.content_hash != LegalChunk.hash_text(chunk.embedding_text)

    minimal = make_chunk(
        unit_type=UnitType.CONSIDERANDO,
        unit_id="cons-12",
        titulo=None,
        capitulo=None,
        seccion=None,
        articulo=None,
        apartado=None,
        heading=None,
    )
    assert minimal.embedding_text == f"DORA · Cdo. 12\n\n{minimal.text}"


@pytest.mark.parametrize(
    "bad_unit_id",
    ["art:19", "art 19", "Art-19", "-art-19", "art--19", ""],
    ids=[
        "con_dos_puntos",
        "con_espacio",
        "con_mayuscula",
        "guion_inicial",
        "doble_guion",
        "vacio",
    ],
)
def test_chunk_rejects_invalid_unit_id(bad_unit_id: str) -> None:
    """Rechaza ``unit_id`` que no cumple ``^[a-z0-9]+(?:-[a-z0-9]+)*$``."""
    with pytest.raises(ValidationError) as exc_info:
        make_chunk(unit_id=bad_unit_id)
    assert exc_info.value.errors()[0]["loc"] == ("unit_id",)


@pytest.mark.parametrize(
    "bad_unit_type",
    [UnitType.CONSIDERANDO, UnitType.ANEXO, UnitType.DISPOSICION],
    ids=["considerando", "anexo", "disposicion"],
)
def test_legal_document_unit_type_only_allows_articulo_or_norma(bad_unit_type: UnitType) -> None:
    """Rechaza tipos de unidad no vinculantes en ``LegalDocument.unit_type``."""
    with pytest.raises(ValidationError) as exc_info:
        make_document(unit_type=bad_unit_type)
    assert exc_info.value.errors()[0]["loc"] == ("unit_type",)


def test_legal_document_requires_fecha_aplicacion_and_defaults() -> None:
    """Valida ``fecha_aplicacion`` obligatorio y el valor por defecto de ``prefer_consolidated``."""
    doc = make_document()
    assert doc.prefer_consolidated is False
    assert doc.fecha_aplicacion == date(2025, 1, 17)

    raw = doc.model_dump()
    del raw["fecha_aplicacion"]
    with pytest.raises(ValidationError) as exc_info:
        LegalDocument(**raw)
    assert exc_info.value.errors()[0]["loc"] == ("fecha_aplicacion",)


def test_legal_chunk_json_round_trip() -> None:
    """Verifica el round-trip JSON directo de ``LegalChunk`` y validación de ``citation_label``."""
    chunk = make_chunk()
    restored = LegalChunk.model_validate_json(chunk.model_dump_json())
    assert restored == chunk

    # Un diccionario sin ``citation_label`` sigue validando correctamente.
    without_label = chunk.model_dump(exclude={"citation_label"})
    assert "citation_label" not in without_label
    assert LegalChunk(**without_label) == chunk

    # Un dump con ``citation_label`` manipulado o nulo se rechaza.
    tampered = chunk.model_dump()
    tampered["citation_label"] = "DORA · Art. 99"
    with pytest.raises(ValidationError):
        LegalChunk(**tampered)

    tampered_null = chunk.model_dump()
    tampered_null["citation_label"] = None
    with pytest.raises(ValidationError):
        LegalChunk(**tampered_null)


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
            norma=Norma.BDE_CIRCULAR_5_2012,
            doc_id="BOE-A-2012-9058",
            short_label="CBE 5/2012",
            publication_date=date(2012, 7, 6),
            fecha_aplicacion=date(2012, 10, 6),
            url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058",
            source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2012-9058",
            source_format=SourceFormat.EURLEX_HTML,
            unit_type=UnitType.NORMA,
        )

    boe_doc = make_document(
        norma=Norma.BDE_CIRCULAR_5_2012,
        doc_id="BOE-A-2012-9058",
        short_label="CBE 5/2012",
        publication_date=date(2012, 7, 6),
        fecha_aplicacion=date(2012, 10, 6),
        url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058",
        source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2012-9058",
        source_format=SourceFormat.BOE_XML,
        unit_type=UnitType.NORMA,
    )
    assert boe_doc.source_format is SourceFormat.BOE_XML
