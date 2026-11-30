"""Tests offline del parser estructural EUR-Lex/Cellar (T1.2)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from finrag.contracts.legal import LegalDocument, Norma, UnitType
from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, load_catalog
from finrag.ingest.eurlex_parser import EurlexParseError, parse_eurlex

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "parsers"


@pytest.fixture(scope="module")
def catalog_by_norma() -> dict[Norma, LegalDocument]:
    """Devuelve el catálogo oficial indexado por ``Norma``."""
    return {doc.norma: doc for doc in load_catalog(DEFAULT_CATALOG_PATH)}


# --- DORA (marcado original oj-) ----------------------------------------------------------


def test_dora_fixture_articulos_considerando_y_notas(
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """DORA: 5 artículos, cons-1 tipado, art. 19 completo y notas al pie eliminadas."""
    doc = catalog_by_norma[Norma.DORA]
    result = parse_eurlex(FIXTURES / "eurlex_original_dora.html", doc, doc.fecha_aplicacion)

    assert result.doc_id == "32022R2554"
    assert result.skipped == []

    articles = [u for u in result.units if u.unit_type is UnitType.ARTICULO]
    recitals = [u for u in result.units if u.unit_type is UnitType.CONSIDERANDO]
    annexes = [u for u in result.units if u.unit_type is UnitType.ANEXO]

    assert [a.unit_id for a in articles] == ["art-1", "art-17", "art-18", "art-19", "art-28"]
    assert [c.unit_id for c in recitals] == ["cons-1"]
    assert annexes == []

    cons1 = recitals[0]
    assert cons1.articulo is None
    assert cons1.capitulo is None
    assert cons1.paragraphs[0].label is None
    assert cons1.paragraphs[0].text.startswith("(1) En la era digital")

    art1 = next(u for u in articles if u.unit_id == "art-1")
    assert art1.capitulo == "CAPÍTULO I — Disposiciones generales"
    assert art1.seccion is None
    assert [p.label for p in art1.paragraphs] == ["1", "2", "3"]
    assert "a) requisitos aplicables" in art1.paragraphs[0].text
    assert "i) la gestión del riesgo" in art1.paragraphs[0].text
    assert "vi) las medidas para la buena gestión" in art1.paragraphs[0].text

    art19 = next(u for u in articles if u.unit_id == "art-19")
    assert art19.capitulo == (
        "CAPÍTULO III — Gestión, clasificación y notificación de incidentes "
        "relacionados con las TIC"
    )
    assert art19.seccion is None
    assert art19.articulo == "19"
    assert art19.heading == (
        "Notificación de los incidentes graves relacionados con las TIC y "
        "notificación voluntaria de las ciberamenazas importantes"
    )
    assert [p.label for p in art19.paragraphs] == [str(i) for i in range(1, 9)]

    p4 = next(p for p in art19.paragraphs if p.label == "4")
    assert "a) una notificación inicial;" in p4.text
    assert "b) un informe intermedio" in p4.text
    assert "c) un informe final" in p4.text

    p6 = next(p for p in art19.paragraphs if p.label == "6")
    assert "d) las autoridades de resolución" in p6.text
    assert "(37)" not in p6.text
    assert "oj-note-tag" not in p6.text
    assert "<" not in p6.text

    art28 = next(u for u in articles if u.unit_id == "art-28")
    assert (
        art28.capitulo
        == "CAPÍTULO V — Gestión del riesgo relacionado con las TIC derivado de terceros"
    )
    assert art28.seccion == (
        "Sección I — Principios fundamentales de una buena gestión del riesgo "
        "relacionado con las TIC derivado de terceros"
    )
    assert [p.label for p in art28.paragraphs] == [str(i) for i in range(1, 11)]
    assert "i) la naturaleza, la escala" in art28.paragraphs[0].text
    assert "\u00a0" not in art28.text


# --- AI Act (marcado consolidado CONVEX) --------------------------------------------------


def test_ai_act_fixture_bis_ter_anexo_y_sin_modref(
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """AI Act: art. 5/6 con '1 bis'/'1 ter', Anexo III tipado y sin marcas ▼M1/▼B."""
    doc = catalog_by_norma[Norma.AI_ACT]
    fecha_consolidada = date(2026, 7, 27)
    result = parse_eurlex(FIXTURES / "eurlex_consolidado_ai_act.html", doc, fecha_consolidada)

    assert result.doc_id == "32024R1689"
    assert [u.unit_id for u in result.units] == ["art-5", "art-6", "anx-iii"]

    art5, art6, anx3 = result.units
    assert art5.unit_type is UnitType.ARTICULO
    assert art5.capitulo == "CAPÍTULO II — PRÁCTICAS DE IA PROHIBIDAS"
    assert art5.seccion is None
    assert art5.heading == "Prácticas de IA prohibidas"
    assert art5.fecha_vigencia == fecha_consolidada
    assert [p.label for p in art5.paragraphs] == [
        "1",
        "1 bis",
        "1 ter",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "8",
    ]
    assert "b bis)" in art5.paragraphs[0].text
    assert "b ter)" in art5.paragraphs[0].text
    assert "El párrafo primero, letra h), se entiende sin perjuicio" in art5.paragraphs[0].text

    assert art6.capitulo == "CAPÍTULO III — SISTEMAS DE IA DE ALTO RIESGO"
    assert art6.seccion == (
        "SECCIÓN 1 — Clasificación de los sistemas de IA como sistemas de alto riesgo"
    )
    assert [p.label for p in art6.paragraphs] == [
        "1",
        "1 bis",
        "1 ter",
        "1 quater",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "8",
    ]
    p3 = next(p for p in art6.paragraphs if p.label == "3")
    assert "El párrafo primero se aplicará cuando se cumpla" in p3.text
    assert "d) que el sistema de IA esté destinado" in p3.text
    assert "siempre se considerarán de alto riesgo" in p3.text

    assert anx3.unit_type is UnitType.ANEXO
    assert anx3.articulo is None
    assert anx3.heading == (
        "Sistemas de IA de alto riesgo a que se refiere el artículo 6, apartado 2"
    )
    assert "1. Biometría" in anx3.text
    assert "8. Administración de justicia y procesos democráticos" in anx3.text

    for unit in result.units:
        assert "▼" not in unit.text
        assert "►" not in unit.text
        assert "◄" not in unit.text
        assert "\u00a0" not in unit.text


# --- RTS 2024/1772 (marcado original oj-) -------------------------------------------------


def test_rts_1772_fixture_articulos_y_apartados(
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """RTS 2024/1772: arts. 1 y 2 con jerarquía, rúbricas y apartados completos."""
    doc = catalog_by_norma[Norma.DORA_RTS_INCIDENTS]
    result = parse_eurlex(FIXTURES / "eurlex_original_rts.html", doc, doc.fecha_aplicacion)

    assert [u.unit_id for u in result.units] == ["art-1", "art-2"]
    art1, art2 = result.units

    assert art1.capitulo == "CAPÍTULO I — CRITERIOS DE CLASIFICACIÓN"
    assert art1.heading == "Clientes, contrapartes financieras y transacciones"
    assert [p.label for p in art1.paragraphs] == ["1", "2", "3", "4", "5"]

    assert art2.heading == "Repercusión en la reputación"
    assert [p.label for p in art2.paragraphs] == ["1", "2"]
    assert (
        "a) el incidente se ha reflejado en los medios de comunicación;" in art2.paragraphs[0].text
    )
    assert "d) la entidad financiera perderá" in art2.paragraphs[0].text


# --- Errores explícitos, limpieza sintética e idempotencia --------------------------------


def test_marcado_desconocido_y_errores_explicitos(
    tmp_path: Path,
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """Lanza EurlexParseError ante marcado HTML desconocido, vacío, ausente o formato erróneo."""
    doc = catalog_by_norma[Norma.DORA]

    unknown_html = tmp_path / "unknown.html"
    unknown_html.write_text(
        "<!DOCTYPE html><html><body><div id='art_1'><p>Texto plano</p></div></body></html>",
        encoding="utf-8",
    )
    with pytest.raises(EurlexParseError, match="Marcado EUR-Lex desconocido"):
        parse_eurlex(unknown_html, doc, doc.fecha_aplicacion)

    empty_html = tmp_path / "empty.html"
    empty_html.write_text("   ", encoding="utf-8")
    with pytest.raises(EurlexParseError, match="vacío"):
        parse_eurlex(empty_html, doc, doc.fecha_aplicacion)

    with pytest.raises(EurlexParseError, match="No existe"):
        parse_eurlex(tmp_path / "missing.html", doc, doc.fecha_aplicacion)

    boe_doc = catalog_by_norma[Norma.BDE_CIRCULAR_2_2016]
    with pytest.raises(EurlexParseError, match="eurlex_html"):
        parse_eurlex(FIXTURES / "eurlex_original_dora.html", boe_doc, boe_doc.fecha_aplicacion)


def test_limpieza_guiones_de_corte_notas_convex_y_exponentes(
    tmp_path: Path,
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """Elimina guiones blandos, llamadas a nota CONVEX y conserva exponentes como 10^25."""
    doc = catalog_by_norma[Norma.AI_ACT]
    synthetic = tmp_path / "convex_clean.html"
    synthetic.write_text(
        """<!DOCTYPE html><html lang="es"><body>
        <div class="eli-subdivision" id="art_51">
          <p class="title-article-norm">Artículo\u00a051</p>
          <div class="eli-title" id="art_51.tit_1">
            <p class="stitle-article-norm">Reglas de clasi\u00adficación</p>
          </div>
          <p class="modref"><a href="#m1">▼M1</a></p>
          <div class="norm">
            <span class="no-parag">1.\u00a0</span>
            <div class="norm inline-element">Según el Reglamento\u00a0(<a
              href="#E0001" id="src.E0001"><span class="superscript">1</span></a>),
              el umbral es 10<span class="superscript">25</span>
              operaciones<span class="superscript">*2</span>.</div>
          </div>
        </div>
        </body></html>""",
        encoding="utf-8",
    )

    result = parse_eurlex(synthetic, doc, date(2026, 8, 2))
    art = result.units[0]
    assert art.heading == "Reglas de clasificación"
    assert art.paragraphs[0].text == "1. Según el Reglamento, el umbral es 10^25 operaciones."


def test_idempotencia_json_identico(catalog_by_norma: dict[Norma, LegalDocument]) -> None:
    """Dos ejecuciones sobre el mismo documento producen exactamente el mismo JSON."""
    dora = catalog_by_norma[Norma.DORA]
    ai_act = catalog_by_norma[Norma.AI_ACT]

    r1 = parse_eurlex(FIXTURES / "eurlex_original_dora.html", dora, dora.fecha_aplicacion)
    r2 = parse_eurlex(FIXTURES / "eurlex_original_dora.html", dora, dora.fecha_aplicacion)
    assert r1 == r2
    assert r1.model_dump_json() == r2.model_dump_json()

    c1 = parse_eurlex(FIXTURES / "eurlex_consolidado_ai_act.html", ai_act, date(2026, 7, 27))
    c2 = parse_eurlex(FIXTURES / "eurlex_consolidado_ai_act.html", ai_act, date(2026, 7, 27))
    assert c1 == c2
    assert c1.model_dump_json() == c2.model_dump_json()


def test_anexo_mica_convex_usa_title_gr_seq_level_1_como_heading(
    catalog_by_norma: dict[Norma, LegalDocument],
) -> None:
    """[P1-2] En CONVEX, p.title-gr-seq-level-1 tras title-annex-1 pasa a heading sin duplicarse."""
    mica = catalog_by_norma[Norma.MICA]
    result = parse_eurlex(FIXTURES / "eurlex_consolidado_mica_anexo.html", mica, date(2024, 1, 9))

    assert len(result.units) == 1
    anexo = result.units[0]
    expected_heading = (
        "REQUISITOS MÍNIMOS DE CAPITAL DE LOS PROVEEDORES DE SERVICIOS DE CRIPTOACTIVOS"
    )
    assert anexo.unit_id == "anx-iv"
    assert anexo.heading == expected_heading
    assert expected_heading not in anexo.text
