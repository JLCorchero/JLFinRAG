"""Tests offline (y prueba de red opcional) del sub-chunker estructural (T1.4)."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pytest

from finrag.contracts.legal import LegalChunk, LegalDocument, Norma, SourceFormat, UnitType
from finrag.ingest import chunker as chunker_mod
from finrag.ingest.boe_parser import parse_boe
from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, load_catalog
from finrag.ingest.chunker import (
    _split_sentence_spans,
    chunk_document,
    chunk_unit,
    load_bge_m3_counter,
)
from finrag.ingest.eurlex_parser import parse_eurlex
from finrag.ingest.units import ParsedParagraph, ParsedUnit, ParseResult

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "parsers"


class WordTokenCounter:
    """Contador determinista sin red basado en número de palabras."""

    def count(self, text: str) -> int:
        if not text.strip():
            return 0
        return len(text.split())


class CharTokenCounter:
    """Contador por caracteres para probar la ventana sobre palabras indivisibles."""

    def count(self, text: str) -> int:
        return len(text)


@pytest.fixture(scope="module")
def catalog_by_norma() -> dict[Norma, LegalDocument]:
    """Devuelve el catálogo oficial indexado por ``Norma``."""
    return {doc.norma: doc for doc in load_catalog(DEFAULT_CATALOG_PATH)}


@pytest.fixture(scope="module")
def word_counter() -> WordTokenCounter:
    """Contador de palabras para tests rápidos y sin red."""
    return WordTokenCounter()


def _reconstruct(chunks: list[LegalChunk]) -> str:
    """Concatena los textos de los chunks normalizando espacios."""
    return " ".join(" ".join(chunk.text for chunk in chunks).split())


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def test_unidad_corta_produce_un_unico_chunk(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """Una unidad por debajo del límite genera 1 chunk literal con ``apartado=None``."""
    doc = catalog_by_norma[Norma.DORA]
    result = parse_eurlex(FIXTURES_DIR / "eurlex_original_dora.html", doc, doc.fecha_aplicacion)
    art17 = next(u for u in result.units if u.unit_id == "art-17")

    chunks = chunk_unit(art17, doc, word_counter, max_tokens=400)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_id == "32022R2554:art-17:0"
    assert chunk.article_id == "DORA:art-17"
    assert chunk.apartado is None
    assert chunk.sub_chunk_index == 0
    assert chunk.sub_chunk_total == 1
    assert chunk.text == art17.text
    assert chunk.token_count == word_counter.count(art17.text) <= 400
    assert chunk.content_hash == LegalChunk.hash_text(art17.text)
    assert chunk.short_label == doc.short_label
    assert chunk.url_oficial == doc.url_oficial
    assert chunk.capitulo == art17.capitulo
    assert chunk.heading == art17.heading
    assert chunk.fecha_vigencia == art17.fecha_vigencia
    assert chunk.embedding_text.endswith(f"\n\n{chunk.text}")
    assert chunk.short_label in chunk.embedding_text.split("\n\n", 1)[0]


def test_dora_art_28_subchunks_rangos_y_reconstruccion(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """DORA art. 28 se divide en N sub-chunks <= max_tokens con rangos y reconstrucción exacta."""
    doc = catalog_by_norma[Norma.DORA]
    result = parse_eurlex(FIXTURES_DIR / "eurlex_original_dora.html", doc, doc.fecha_aplicacion)
    art28 = next(u for u in result.units if u.unit_id == "art-28")

    max_tokens = 300
    chunks = chunk_unit(art28, doc, word_counter, max_tokens=max_tokens)

    assert len(chunks) > 1
    assert all(chunk.token_count <= max_tokens for chunk in chunks)
    assert all(chunk.token_count == word_counter.count(chunk.text) for chunk in chunks)
    assert all(chunk.article_id == "DORA:art-28" for chunk in chunks)
    assert all(chunk.unit_id == "art-28" for chunk in chunks)
    assert [chunk.sub_chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.sub_chunk_total == len(chunks) for chunk in chunks)

    # Con límite de 300 palabras: 1 (209) cabe solo; 2 (173) cabe solo; 4+5 (139+79=218) se agrupan.
    apartados = [chunk.apartado for chunk in chunks]
    assert "4-5" in apartados
    assert "8" in apartados
    assert all(ap is not None for ap in apartados)

    assert _reconstruct(chunks) == _normalize_ws(art28.text)


def test_apartado_gigante_corte_conservador_por_frases_sin_romper_abreviaturas(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """Un apartado gigante corta por frases respetando abreviaturas jurídicas y decimales."""
    doc = catalog_by_norma[Norma.DORA]
    s1 = (
        "4. Conforme al art. 5 y los arts. 6 y 7, apdo. 2, núm. 3 y n.º 4, letra a) del "
        "Reglamento (UE) 2022/2554, el Sr. García aplicará, p. ej. un umbral de 3.14 puntos "
        "y revisará el art. 19.4 de la norma."
    )
    s2 = (
        "El comité evaluará las medidas técnicas adicionales antes del cierre del ejercicio "
        "y documentará el resultado completo en el registro interno."
    )
    s3 = (
        "Las entidades conservarán la evidencia auditada durante cinco años conforme a los "
        "criterios de supervisión."
    )
    paragraph_text = f"{s1} {s2} {s3}"

    unit = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-99",
        articulo="99",
        heading="Prueba sintética",
        paragraphs=[ParsedParagraph(label="4", text=paragraph_text)],
        fecha_vigencia=date(2025, 1, 17),
        source_order=0,
    )

    spans = _split_sentence_spans(paragraph_text)
    sentences = [paragraph_text[start:end] for start, end in spans]
    assert sentences == [s1, s2, s3]

    # Ninguna frase supera 45 palabras, pero las tres juntas (~77) superan el límite.
    chunks = chunk_unit(unit, doc, word_counter, max_tokens=45)
    assert len(chunks) == 2
    assert chunks[0].text == s1
    assert chunks[1].text == f"{s2} {s3}"
    assert all(chunk.apartado == "4" for chunk in chunks)
    assert all(chunk.token_count <= 45 for chunk in chunks)
    assert _reconstruct(chunks) == _normalize_ws(unit.text)


def test_frase_gigante_cae_a_ventana_de_tokens_y_palabra_indivisible(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """Si una única frase supera ``max_tokens``, se trocea por ventana de tokens."""
    doc = catalog_by_norma[Norma.DORA]
    giant_sentence = " ".join(f"palabra{i}" for i in range(1, 38))
    unit = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-100",
        articulo="100",
        paragraphs=[ParsedParagraph(label="2", text=giant_sentence)],
        fecha_vigencia=date(2025, 1, 17),
        source_order=0,
    )

    chunks = chunk_unit(unit, doc, word_counter, max_tokens=10)
    assert len(chunks) == 4
    assert [chunk.token_count for chunk in chunks] == [10, 10, 10, 7]
    assert all(chunk.apartado == "2" for chunk in chunks)
    assert _reconstruct(chunks) == _normalize_ws(unit.text)

    # Caso extremo: token sin espacios que supera max_tokens medido en caracteres.
    unspaced = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-101",
        articulo="101",
        paragraphs=[ParsedParagraph(label="1", text="X" * 25)],
        fecha_vigencia=date(2025, 1, 17),
        source_order=0,
    )
    char_chunks = chunk_unit(unspaced, doc, CharTokenCounter(), max_tokens=10)
    assert [chunk.text for chunk in char_chunks] == ["X" * 10, "X" * 10, "X" * 5]
    assert all(chunk.apartado == "1" for chunk in char_chunks)


@pytest.mark.parametrize(
    ("norma", "fixture_name", "use_eurlex"),
    [
        (Norma.DORA, "eurlex_original_dora.html", True),
        (Norma.BDE_CIRCULAR_2_2016, "boe_consolidado_2_2016.xml", False),
    ],
)
def test_documento_completo_sin_mezcla_y_chunk_ids_unicos(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
    norma: Norma,
    fixture_name: str,
    use_eurlex: bool,
) -> None:
    """En un documento completo, los ``chunk_id`` son únicos y nunca se mezclan unidades."""
    doc = catalog_by_norma[norma]
    path = FIXTURES_DIR / fixture_name
    result = parse_eurlex(path, doc, doc.fecha_aplicacion) if use_eurlex else parse_boe(path, doc)

    max_tokens = 150
    chunks = chunk_document(result, doc, word_counter, max_tokens=max_tokens)

    assert chunks
    chunk_ids = [chunk.chunk_id for chunk in chunks]
    assert len(chunk_ids) == len(set(chunk_ids))
    assert all(chunk.token_count <= max_tokens for chunk in chunks)

    # El orden de aparición de las unidades debe seguir estrictamente source_order.
    seen_order: list[str] = []
    for chunk in chunks:
        if not seen_order or seen_order[-1] != chunk.unit_id:
            seen_order.append(chunk.unit_id)
    expected_order = [u.unit_id for u in sorted(result.units, key=lambda u: u.source_order)]
    assert seen_order == expected_order

    # Reconstrucción exacta para todas y cada una de las unidades.
    by_unit: dict[str, list[LegalChunk]] = {}
    for chunk in chunks:
        by_unit.setdefault(chunk.unit_id, []).append(chunk)
    for unit in result.units:
        assert _reconstruct(by_unit[unit.unit_id]) == _normalize_ws(unit.text)


def test_unidades_sin_etiqueta_mantienen_apartado_none_e_idempotencia(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """Párrafos sin etiqueta producen ``apartado=None`` incluso al sub-chunkearse."""
    doc_boe = catalog_by_norma[Norma.BDE_CIRCULAR_5_2012]
    res_boe = parse_boe(FIXTURES_DIR / "boe_consolidado_5_2012.xml", doc_boe)
    norma8 = next(u for u in res_boe.units if u.unit_id == "norma-8")
    assert all(p.label is None for p in norma8.paragraphs)

    chunks_sub = chunk_unit(norma8, doc_boe, word_counter, max_tokens=60)
    assert len(chunks_sub) > 1
    assert all(chunk.apartado is None for chunk in chunks_sub)
    assert _reconstruct(chunks_sub) == _normalize_ws(norma8.text)

    # Idempotencia sobre documento completo.
    run_a = chunk_document(res_boe, doc_boe, word_counter, max_tokens=80)
    run_b = chunk_document(res_boe, doc_boe, word_counter, max_tokens=80)
    assert [c.model_dump_json() for c in run_a] == [c.model_dump_json() for c in run_b]


def test_validaciones_de_contrato_en_chunker(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
) -> None:
    """Rechaza ``max_tokens < 1`` y discrepancias entre ``LegalDocument`` y unidad/resultado."""
    doc_dora = catalog_by_norma[Norma.DORA]
    doc_ai = catalog_by_norma[Norma.AI_ACT]
    result = parse_eurlex(
        FIXTURES_DIR / "eurlex_original_dora.html", doc_dora, doc_dora.fecha_aplicacion
    )
    unit = result.units[0]

    with pytest.raises(ValueError, match="max_tokens"):
        chunk_unit(unit, doc_dora, word_counter, max_tokens=0)

    with pytest.raises(ValueError, match="pertenece"):
        chunk_unit(unit, doc_ai, word_counter, max_tokens=400)

    with pytest.raises(ValueError, match="norma"):
        mismatched_doc = LegalDocument(
            norma=Norma.MICA,
            doc_id=doc_dora.doc_id,
            short_label="X",
            title="Doc de prueba",
            issuer="UE",
            publication_date=date(2023, 1, 1),
            fecha_aplicacion=date(2024, 1, 1),
            url_oficial=doc_dora.url_oficial,
            source_url=doc_dora.source_url,
            source_format=SourceFormat.EURLEX_HTML,
            unit_type=UnitType.ARTICULO,
        )
        chunk_unit(unit, mismatched_doc, word_counter, max_tokens=400)

    empty_other_result = ParseResult(doc_id=doc_ai.doc_id, units=[])
    with pytest.raises(ValueError, match="ParseResult"):
        chunk_document(empty_other_result, doc_dora, word_counter, max_tokens=400)


def test_lista_definiciones_corta_por_elementos_sin_partir_ni_ventana(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lista ``n) «término»: ...;`` y viñetas se cortan entre elementos sin ventana."""

    def _forbid_window(*args: object, **kwargs: object) -> list[str]:
        raise AssertionError("No debe recurrir a la ventana de tokens en listas bien delimitadas.")

    monkeypatch.setattr(chunker_mod, "_split_by_token_window", _forbid_window)

    doc = catalog_by_norma[Norma.DORA]
    items = [
        f"{n}) «término número {n}»: obligación de control operativo continuo del sistema crítico"
        for n in range(1, 13)
    ]
    items.extend(
        [
            "a) requisito específico de acceso para entidades participantes en la cámara",
            "aa) requisito ampliado para proveedores terceros de servicios esenciales",
            "i) registro detallado de incidencias graves en el entorno productivo",
            "ii) conservación íntegra de trazas durante el periodo mínimo legal",
            "— verificación independiente por auditoría interna cada ejercicio",
            "- notificación previa a la autoridad competente en el plazo fijado",
            "• revisión anual aprobada por el órgano de dirección.",
        ]
    )
    list_text = (
        "A efectos del presente Reglamento, se entenderá por:\n"
        + ";\n".join(items[:-1])
        + f";\n{items[-1]}"
    )

    unit = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-3",
        articulo="3",
        heading="Definiciones",
        paragraphs=[ParsedParagraph(label=None, text=list_text)],
        fecha_vigencia=date(2025, 1, 17),
        source_order=0,
    )

    chunks = chunk_unit(unit, doc, word_counter, max_tokens=45)
    assert len(chunks) > 4
    assert all(chunk.token_count <= 45 for chunk in chunks)
    # Ningún elemento queda partido por la mitad: cada chunk termina en ':', ';' o '.'.
    for chunk in chunks:
        assert chunk.text.endswith((":", ";", "."))
        assert not chunk.text.startswith(("«", "de ", "para "))
    assert _reconstruct(chunks) == _normalize_ws(unit.text)


def test_enumeracion_en_linea_con_punto_y_coma_sin_ventana(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enumeración en línea separada por ``; `` + minúscula corta sin caer a ventana."""

    def _forbid_window(*args: object, **kwargs: object) -> list[str]:
        raise AssertionError("No debe recurrir a la ventana de tokens en enumeraciones con ';'.")

    monkeypatch.setattr(chunker_mod, "_split_by_token_window", _forbid_window)

    doc = catalog_by_norma[Norma.DORA]
    clauses = [
        "Las microempresas no estarán obligadas a crear un cargo específico para proveedores",
        "a designar a un miembro de la alta dirección responsable del seguimiento continuo",
        "a documentar y revisar al menos una vez al año el marco de gestión del riesgo",
        "a someter a auditoría interna periódicamente los planes de respuesta y recuperación",
        "a comunicar a las autoridades competentes una estimación anual de costes agregados",
        "a mantener capacidades de redundancia técnica proporcionales a su perfil de riesgo.",
    ]
    inline_text = "; ".join(clauses)

    unit = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.CONSIDERANDO,
        unit_id="cons-43",
        paragraphs=[ParsedParagraph(label=None, text=inline_text)],
        fecha_vigencia=date(2025, 1, 17),
        source_order=0,
    )

    chunks = chunk_unit(unit, doc, word_counter, max_tokens=30)
    assert len(chunks) >= 3
    assert all(chunk.token_count <= 30 for chunk in chunks)
    assert all(chunk.text.endswith((";", ".")) for chunk in chunks)
    assert _reconstruct(chunks) == _normalize_ws(unit.text)


def test_presupuesto_efectivo_descuenta_cabecera_y_no_supera_512_en_embedding_text(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter: WordTokenCounter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Descuenta ``embedding_header`` de 512 y avisa si deja menos de 128 tokens."""
    doc = catalog_by_norma[Norma.DORA_RTS_ICT_RISK]

    # Cabecera larga (~190 palabras): fuerza presupuesto efectivo < 400 (~320), pero >= 128.
    long_heading = " ".join(f"cabecera{i}" for i in range(180))
    body_sentences = " ".join(
        f"La entidad aplicará controles técnicos verificables en el bloque número {i}."
        for i in range(1, 70)
    )
    unit_long_header = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-15",
        articulo="15",
        titulo=" ".join(f"titulo{i}" for i in range(10)),
        capitulo=" ".join(f"capitulo{i}" for i in range(10)),
        heading=long_heading,
        paragraphs=[ParsedParagraph(label="1", text=body_sentences)],
        fecha_vigencia=doc.fecha_aplicacion,
        source_order=0,
    )

    chunks = chunk_unit(unit_long_header, doc, word_counter, max_tokens=400)
    assert len(chunks) > 1
    assert all(word_counter.count(chunk.embedding_text) <= 512 for chunk in chunks)
    assert all(chunk.token_count < 400 for chunk in chunks)
    assert _reconstruct(chunks) == _normalize_ws(unit_long_header.text)

    # Cabecera extrema (> 382 palabras): aplica mínimo de 128 y registra warning.
    huge_heading = " ".join(f"extrema{i}" for i in range(400))
    unit_huge_header = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-16",
        articulo="16",
        heading=huge_heading,
        paragraphs=[ParsedParagraph(label="1", text=body_sentences)],
        fecha_vigencia=doc.fecha_aplicacion,
        source_order=1,
    )
    with caplog.at_level(logging.WARNING, logger="finrag.ingest.chunker"):
        floor_chunks = chunk_unit(unit_huge_header, doc, word_counter, max_tokens=400)
    assert len(floor_chunks) > 1
    assert all(chunk.token_count <= 128 for chunk in floor_chunks)
    assert "128" in caplog.text


@pytest.mark.network
def test_load_bge_m3_counter_y_dora_art_28_real(
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """Prueba con red (saltada por defecto) del tokenizer oficial de ``BAAI/bge-m3``."""
    counter = load_bge_m3_counter()
    assert counter.count("Artículo 19. Notificación de incidentes graves.") > 5

    doc = catalog_by_norma[Norma.DORA]
    result = parse_eurlex(FIXTURES_DIR / "eurlex_original_dora.html", doc, doc.fecha_aplicacion)
    art28 = next(u for u in result.units if u.unit_id == "art-28")
    chunks = chunk_unit(art28, doc, counter, max_tokens=400)

    assert len(chunks) > 1
    assert all(chunk.token_count <= 400 for chunk in chunks)
    assert all(counter.count(chunk.embedding_text) <= 512 for chunk in chunks)
    assert _reconstruct(chunks) == _normalize_ws(art28.text)


def test_evita_chunks_huerfanos_epigrafe_item_y_cierre(
    catalog_by_norma: dict[Norma, LegalDocument],
    word_counter,
) -> None:
    """[P1-3] Epígrafes e ítems breves (< 30 tokens) no se emiten solos ni cierran chunk."""
    doc = catalog_by_norma[Norma.AI_ACT]
    counter = word_counter

    # 1) Epígrafe inicial breve ("A) Entidades cedentes.") seguido de párrafo largo.
    unit_epigrafe = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-901",
        articulo="901",
        heading="Epígrafe inicial",
        paragraphs=[
            ParsedParagraph(label=None, text="A) Entidades cedentes."),
            ParsedParagraph(
                label="1",
                text=(
                    "1. " + " ".join(["palabra"] * 220) + ". Otra " + " ".join(["otra"] * 219) + "."
                ),
            ),
        ],
        fecha_vigencia=doc.fecha_aplicacion,
        source_order=0,
    )
    chunks_epi = chunk_unit(unit_epigrafe, doc, counter, max_tokens=400)
    assert all(c.token_count >= 30 for c in chunks_epi)
    assert chunks_epi[0].text.startswith("A) Entidades cedentes.")

    # 2) Epígrafe intermedio ("3. Eurodac") no cierra chunk, sino que encabeza el siguiente.
    unit_cierre = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ANEXO,
        unit_id="anx-x",
        heading="Sistemas",
        paragraphs=[
            ParsedParagraph(label="1", text="1. Sistema uno " + " ".join(["texto"] * 240) + "."),
            ParsedParagraph(label="2", text="2. Sistema dos " + " ".join(["dato"] * 80) + "."),
            ParsedParagraph(label=None, text="3. Eurodac"),
            ParsedParagraph(
                label=None, text="Reglamento Eurodac " + " ".join(["norma"] * 180) + "."
            ),
        ],
        fecha_vigencia=doc.fecha_aplicacion,
        source_order=1,
    )
    chunks_cierre = chunk_unit(unit_cierre, doc, counter, max_tokens=400)
    assert not chunks_cierre[0].text.endswith("3. Eurodac")
    assert chunks_cierre[1].text.startswith("3. Eurodac\n\nReglamento Eurodac")

    # 3) Ítem breve suelto tras chunk casi lleno se une al siguiente si cabe.
    unit_item = ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id="art-902",
        articulo="902",
        heading="Ítem suelto",
        paragraphs=[
            ParsedParagraph(
                label="5",
                text=(
                    "5. En particular:\n"
                    + "a) "
                    + " ".join(["clausula"] * 375)
                    + ";\n"
                    + "k) los conflictos de intereses, de conformidad con el artículo 32."
                ),
            ),
            ParsedParagraph(label=None, text="Cuando los emisores celebren acuerdos adicionales."),
        ],
        fecha_vigencia=doc.fecha_aplicacion,
        source_order=2,
    )
    chunks_item = chunk_unit(unit_item, doc, counter, max_tokens=400)
    assert all(c.token_count >= 30 for c in chunks_item)
    assert "k) los conflictos de intereses" in chunks_item[-1].text
    assert "Cuando los emisores" in chunks_item[-1].text
