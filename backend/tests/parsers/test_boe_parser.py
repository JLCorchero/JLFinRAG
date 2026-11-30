"""Tests unitarios y sobre fixtures offline para el parser BOE XML consolidado (T1.3)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from finrag.contracts.legal import LegalDocument, Norma, SourceFormat, UnitType
from finrag.ingest._boe_ordinals import match_derogation_marker, normalize_norma_number
from finrag.ingest.boe_parser import BOEParseError, parse_boe

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "parsers"


def _make_boe_doc(
    *,
    norma: Norma = Norma.BDE_CIRCULAR_2_2016,
    doc_id: str = "BOE-A-2016-1238",
    short_label: str = "CBE 2/2016",
    fecha_aplicacion: date = date(2016, 2, 10),
) -> LegalDocument:
    return LegalDocument(
        norma=norma,
        doc_id=doc_id,
        short_label=short_label,
        title=f"Circular de prueba {short_label}",
        issuer="Banco de España",
        publication_date=fecha_aplicacion,
        fecha_aplicacion=fecha_aplicacion,
        url_oficial=f"https://www.boe.es/buscar/act.php?id={doc_id}",
        source_url=f"https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{doc_id}",
        source_format=SourceFormat.BOE_XML,
        unit_type=UnitType.NORMA,
    )


def _write_xml(tmp_path: Path, filename: str, body: str) -> Path:
    path = tmp_path / filename
    path.write_text(f'<?xml version="1.0" encoding="utf-8"?>\n{body}', encoding="utf-8")
    return path


# --- Ordinales y numeración ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("primera", "1"),
        ("décima", "10"),
        ("vigésima tercera", "23"),
        ("centésima segunda", "102"),
        ("5 bis", "5 bis"),
        ("5.ª", "5"),
        ("quinta bis", "5 bis"),
        ("decimotercera", "13"),
        ("43 septies", "43 septies"),
    ],
)
def test_normalize_norma_number_ordinales_y_sufijos(raw: str, expected: str) -> None:
    """Convierte ordinales españoles (hasta centenas), dígitos y sufijos latinos."""
    assert normalize_norma_number(raw) == expected


# --- Circular 2/2016 (fixture multi-versión) ----------------------------------------------


def test_boe_2_2016_norma_1_regresion_multiversion_y_contexto() -> None:
    """Norma 1 toma la versión vigente 2022-04-07 (nunca la de 2016) y hereda CAPÍTULO 1."""
    doc = _make_boe_doc()
    result = parse_boe(FIXTURES_DIR / "boe_consolidado_2_2016.xml", doc)
    by_id = {u.unit_id: u for u in result.units}

    norma1 = by_id["norma-1"]
    assert norma1.unit_type is UnitType.NORMA
    assert norma1.articulo == "1"
    assert norma1.heading == "Definiciones"
    assert norma1.capitulo == "CAPÍTULO 1 — Definiciones y ámbito de aplicación"
    assert norma1.seccion is None
    assert norma1.fecha_vigencia == date(2022, 4, 7)

    # Regresión multi-versión: texto nuevo de 2022-04-07 y ausencia del texto derogado de 2016.
    assert "Reglamento Delegado (UE) n.º 2021/923" in norma1.text
    assert "“Delegación” será un acuerdo" in norma1.text
    assert "Reglamento Delegado (UE) n.º 604/2014" not in norma1.text
    # Las notas al pie editoriales (blockquote) quedan fuera del texto legal.
    assert "Se modifica la definición 7" not in norma1.text

    # Párrafos introductorios (None) + apartados 1..8 con letras a)/b) dentro de 3.
    expected_labels = [None, None, "1", "2", "3", "4", "5", "6", "7", "8"]
    assert [p.label for p in norma1.paragraphs] == expected_labels
    apartado3 = next(p for p in norma1.paragraphs if p.label == "3")
    assert "a) El valor total de sus activos" in apartado3.text
    assert "b) La cuota de mercado" in apartado3.text


def test_boe_2_2016_norma_3_y_norma_70() -> None:
    """Norma 3 usa versión 2022-01-12 y Norma 70 hereda CAPÍTULO 10 con apartados 1-3."""
    doc = _make_boe_doc()
    result = parse_boe(FIXTURES_DIR / "boe_consolidado_2_2016.xml", doc)
    by_id = {u.unit_id: u for u in result.units}

    norma3 = by_id["norma-3"]
    assert norma3.fecha_vigencia == date(2022, 1, 12)
    assert norma3.capitulo == "CAPÍTULO 1 — Definiciones y ámbito de aplicación"
    assert "artículo 430 bis" in norma3.text
    assert "artículo 101 del Reglamento" not in norma3.text
    assert "Se modifica por la norma única" not in norma3.text

    norma70 = by_id["norma-70"]
    assert norma70.articulo == "70"
    assert norma70.capitulo == "CAPÍTULO 10 — Límites a la concentración sectorial"
    assert norma70.fecha_vigencia == date(2022, 1, 12)
    assert [p.label for p in norma70.paragraphs] == ["1", "2", "3"]
    apartado2 = norma70.paragraphs[1]
    assert "a) La concentración agregada" in apartado2.text
    assert "g) Los criterios que" in apartado2.text


# --- Circular 5/2012 (ordinales, apartados y variante sin numerar) -------------------------


def test_boe_5_2012_norma_primera_quinta_y_octava() -> None:
    """Norma primera -> '1'; Norma quinta con 5 apartados y letras; Norma octava sin numerar."""
    doc = _make_boe_doc(
        norma=Norma.BDE_CIRCULAR_5_2012,
        doc_id="BOE-A-2012-9058",
        short_label="CBE 5/2012",
        fecha_aplicacion=date(2012, 10, 6),
    )
    result = parse_boe(FIXTURES_DIR / "boe_consolidado_5_2012.xml", doc)
    by_id = {u.unit_id: u for u in result.units}

    primera = by_id["norma-1"]
    assert primera.articulo == "1"
    assert primera.heading == "Objeto"
    assert primera.capitulo == "CAPÍTULO I — Objeto y ámbito de aplicación"
    assert primera.fecha_vigencia == date(2022, 10, 6)
    assert "Orden ECE/1263/2019" in primera.text
    assert "Redacción anterior:" not in primera.text
    assert "Orden EHA/1608/2010" not in primera.text

    quinta = by_id["norma-5"]
    assert quinta.articulo == "5"
    assert quinta.capitulo == "CAPÍTULO II — Información general al público"
    assert quinta.fecha_vigencia == date(2019, 4, 5)
    assert [p.label for p in quinta.paragraphs] == ["1", "2", "3", "4", "5"]
    assert "a) que impliquen riesgos especiales" in quinta.paragraphs[1].text
    assert "d) o cuya comercialización" in quinta.paragraphs[1].text
    assert "c) En el caso de que, antes de iniciar" in quinta.paragraphs[3].text
    assert "Se modifica el primer párrafo" not in quinta.text

    octava = by_id["norma-8"]
    assert octava.articulo == "8"
    assert octava.heading == "Información contractual. Casos especiales"
    assert (
        octava.capitulo
        == "CAPÍTULO IV — Información contractual e información posterior al contrato"
    )
    assert octava.fecha_vigencia == date(2022, 10, 6)
    assert len(octava.paragraphs) == 3
    assert all(p.label is None for p in octava.paragraphs)
    assert "Orden 1263/2019" in octava.text
    assert "Orden EHA/1608/2010" not in octava.text


# --- Circular 1/2026 (apartados con letras/romanos y exclusión de ANEJO) ------------------


def test_boe_1_2026_norma_primera_segunda_y_anejo_excluido() -> None:
    """Norma primera con apartados 1-3 y letras; Norma segunda con i)-iv); ANEJO en skipped."""
    doc = _make_boe_doc(
        norma=Norma.BDE_CIRCULAR_1_2026,
        doc_id="BOE-A-2026-22720",
        short_label="CBE 1/2026",
        fecha_aplicacion=date(2026, 11, 19),
    )
    result = parse_boe(FIXTURES_DIR / "boe_consolidado_1_2026.xml", doc)
    by_id = {u.unit_id: u for u in result.units}

    assert set(by_id) == {"norma-1", "norma-2"}

    primera = by_id["norma-1"]
    assert primera.fecha_vigencia == date(2026, 11, 19)
    assert [p.label for p in primera.paragraphs] == ["1", "2", "3"]
    assert "a) Entidades de crédito" in primera.paragraphs[0].text
    assert "j) Los prestamistas inmobiliarios" in primera.paragraphs[0].text
    assert "b) Las sucursales en un Estado miembro" in primera.paragraphs[2].text

    segunda = by_id["norma-2"]
    assert [p.label for p in segunda.paragraphs] == ["1", "2", "3", "4", "5", "6", "7"]
    assert "i) Crédito comercial:" in segunda.paragraphs[0].text
    assert "iv) Préstamos de recompra inversa:" in segunda.paragraphs[0].text
    assert "1) Operaciones con recurso:" in segunda.paragraphs[0].text

    assert len(result.skipped) == 1
    assert result.skipped[0].unit_id == "anejo"
    assert result.skipped[0].reason == "anexo excluido"


# --- Versiones desordenadas, derogadas, disposiciones, tablas e idempotencia ---------------


def test_versiones_ordenadas_por_fecha_aunque_vengan_invertidas(tmp_path: Path) -> None:
    """No asume el orden del XML al elegir la versión con mayor fecha_vigencia."""
    xml_path = _write_xml(
        tmp_path,
        "invertido.xml",
        """
<response><data><texto>
  <bloque id="n1" tipo="precepto" titulo="Norma 1">
    <version fecha_vigencia="20240501">
      <p class="articulo">Norma 1. Vigente.</p>
      <p class="parrafo">Texto vigente de 2024.</p>
    </version>
    <version fecha_vigencia="20160210">
      <p class="articulo">Norma 1. Antigua.</p>
      <p class="parrafo">Texto obsoleto de 2016.</p>
    </version>
  </bloque>
</texto></data></response>
""",
    )
    result = parse_boe(xml_path, _make_boe_doc())
    assert len(result.units) == 1
    assert result.units[0].fecha_vigencia == date(2024, 5, 1)
    assert result.units[0].text == "Texto vigente de 2024."


def test_derogada_en_version_vigente_se_excluye_en_skipped(tmp_path: Path) -> None:
    """XML mínimo inline cuya versión vigente es '(Derogada)' va a skipped, nunca a units."""
    xml_path = _write_xml(
        tmp_path,
        "derogada.xml",
        """
<response><data><texto>
  <bloque id="n5" tipo="precepto" titulo="Norma 5">
    <version fecha_vigencia="20160210">
      <p class="articulo">Norma 5. Requisito antiguo.</p>
      <p class="parrafo">Contenido original.</p>
    </version>
    <version fecha_vigencia="20220407">
      <p class="articulo">Norma 5. Requisito antiguo.</p>
      <p class="parrafo"><strong>(Derogada)</strong></p>
      <blockquote><p class="nota_pie">Se deroga por la Circular 3/2022.</p></blockquote>
    </version>
  </bloque>
  <bloque id="n6" tipo="precepto" titulo="Norma 6">
    <version fecha_vigencia="20220407">
      <p class="articulo">Norma 6. Activa.</p>
      <p class="parrafo">Contenido vigente.</p>
    </version>
  </bloque>
</texto></data></response>
""",
    )
    result = parse_boe(xml_path, _make_boe_doc())
    assert [u.unit_id for u in result.units] == ["norma-6"]
    assert len(result.skipped) == 1
    assert result.skipped[0].unit_id == "norma-5"
    assert result.skipped[0].reason == "derogada: (Derogada)"


@pytest.mark.parametrize(
    ("text", "is_disp_derogatoria", "expected_match"),
    [
        ("(Derogada)", False, "(Derogada)"),
        ("Derogado.", False, "Derogado."),
        ("(SUPRIMIDA)", False, "(SUPRIMIDA)"),
        ("Suprimido", False, "Suprimido"),
        ("Sin contenido", False, "Sin contenido"),
        ("(sin contenido).", False, "(sin contenido)."),
        ("Queda derogada.", False, "Queda derogada."),
        ("Queda derogada por la Circular 3/2022.", False, "Queda derogada por la Circular 3/2022."),
        (
            "Queda derogada la Circular 8/1990, de 7 de septiembre.",
            True,
            None,
        ),
    ],
)
def test_patrones_derogacion(
    text: str, is_disp_derogatoria: bool, expected_match: str | None
) -> None:
    """Valida todas las variantes de derogación/supresión y protege disposiciones derogatorias."""
    assert (
        match_derogation_marker(text, is_derogatory_disposition=is_disp_derogatoria)
        == expected_match
    )


def test_disposiciones_jerarquia_tablas_y_nota_pie(tmp_path: Path) -> None:
    """Cubre disposiciones en kebab-case, secciones/capítulos, tablas con '|' y nota_pie."""
    xml_path = _write_xml(
        tmp_path,
        "completo.xml",
        """
<response><data><texto>
  <bloque id="ni" tipo="nota_inicial">
    <version fecha_vigencia="20240101"><p>Nota inicial.</p></version>
  </bloque>
  <bloque id="pr" tipo="preambulo">
    <version fecha_vigencia="20240101"><p>Preámbulo.</p></version>
  </bloque>
  <bloque id="t1" tipo="encabezado" titulo="TÍTULO I">
    <version fecha_vigencia="20240101">
      <p class="titulo_num">TÍTULO I</p>
      <p class="titulo_tit">Disposiciones generales</p>
    </version>
  </bloque>
  <bloque id="c1" tipo="encabezado" titulo="CAPÍTULO I">
    <version fecha_vigencia="20240101">
      <p class="capitulo_num">CAPÍTULO I</p>
      <p class="capitulo_tit">Gobierno</p>
    </version>
  </bloque>
  <bloque id="s1" tipo="encabezado" titulo="Sección 1">
    <version fecha_vigencia="20240101">
      <p class="seccion">Sección 1.ª Idoneidad</p>
    </version>
  </bloque>
  <bloque id="n5b" tipo="precepto" titulo="Norma 5 bis">
    <version fecha_vigencia="20240101">
      <p class="articulo">Norma 5 bis. Estados periódicos.</p>
      <p class="parrafo">1. Se remitirán los estados:</p>
      <table class="tabla">
        <thead>
          <tr><th class="cabeza_tabla">Estado</th><th class="cabeza_tabla">Plazo</th></tr>
        </thead>
        <tbody>
          <tr><td class="cuerpo_tabla_izq">E1</td><td class="cuerpo_tabla_centro">Anual</td></tr>
        </tbody>
      </table>
      <p class="nota_pie">Nota al pie suelta.</p>
    </version>
  </bloque>
  <bloque id="dt2" tipo="precepto" titulo="Disposición transitoria 2.ª">
    <version fecha_vigencia="20240101">
      <p class="articulo">Disposición transitoria 2.ª Adaptación.</p>
      <p class="parrafo">Plazo de seis meses.</p>
    </version>
  </bloque>
  <bloque id="df1" tipo="precepto" titulo="Disposición final primera">
    <version fecha_vigencia="20240101">
      <p class="articulo">Disposición final primera. Entrada en vigor.</p>
      <p class="parrafo">Al día siguiente.</p>
    </version>
  </bloque>
  <bloque id="fi" tipo="firma">
    <version fecha_vigencia="20240101"><p>El Gobernador.</p></version>
  </bloque>
</texto></data></response>
""",
    )
    result = parse_boe(xml_path, _make_boe_doc())
    by_id = {u.unit_id: u for u in result.units}
    assert list(by_id) == ["norma-5-bis", "disp-transitoria-2", "disp-final-primera"]

    n5b = by_id["norma-5-bis"]
    assert n5b.articulo == "5 bis"
    assert n5b.titulo == "TÍTULO I — Disposiciones generales"
    assert n5b.capitulo == "CAPÍTULO I — Gobierno"
    assert n5b.seccion == "Sección 1.ª Idoneidad"
    assert "Estado | Plazo\nE1 | Anual" in n5b.paragraphs[0].text
    assert "Nota al pie suelta" not in n5b.text

    dt2 = by_id["disp-transitoria-2"]
    assert dt2.unit_type is UnitType.DISPOSICION
    assert dt2.articulo is None
    assert dt2.heading == "Adaptación"
    assert dt2.capitulo is None

    df1 = by_id["disp-final-primera"]
    assert df1.unit_type is UnitType.DISPOSICION
    assert df1.articulo is None
    assert df1.heading == "Entrada en vigor"


def test_errores_de_entrada(tmp_path: Path) -> None:
    """Rechaza documentos no BOE_XML o XML sin estructura consolidada."""
    eurlex_doc = LegalDocument(
        norma=Norma.DORA,
        doc_id="32022R2554",
        short_label="DORA",
        title="DORA",
        issuer="PE y Consejo",
        publication_date=date(2022, 12, 27),
        fecha_aplicacion=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
        source_url="https://publications.europa.eu/resource/celex/32022R2554",
        source_format=SourceFormat.EURLEX_HTML,
        unit_type=UnitType.ARTICULO,
    )
    with pytest.raises(ValueError, match="boe_xml"):
        parse_boe(FIXTURES_DIR / "boe_consolidado_2_2016.xml", eurlex_doc)

    bad_xml = _write_xml(
        tmp_path, "sin_bloques.xml", "<documento><texto><p>X</p></texto></documento>"
    )
    with pytest.raises(BOEParseError, match="bloque"):
        parse_boe(bad_xml, _make_boe_doc())


@pytest.mark.parametrize(
    ("fixture_name", "norma", "doc_id", "short_label", "fecha_ap"),
    [
        (
            "boe_consolidado_2_2016.xml",
            Norma.BDE_CIRCULAR_2_2016,
            "BOE-A-2016-1238",
            "CBE 2/2016",
            date(2016, 2, 10),
        ),
        (
            "boe_consolidado_5_2012.xml",
            Norma.BDE_CIRCULAR_5_2012,
            "BOE-A-2012-9058",
            "CBE 5/2012",
            date(2012, 10, 6),
        ),
        (
            "boe_consolidado_1_2026.xml",
            Norma.BDE_CIRCULAR_1_2026,
            "BOE-A-2026-22720",
            "CBE 1/2026",
            date(2026, 11, 19),
        ),
    ],
)
def test_boe_parser_idempotente(
    fixture_name: str,
    norma: Norma,
    doc_id: str,
    short_label: str,
    fecha_ap: date,
) -> None:
    """Dos ejecuciones sobre el mismo XML producen exactamente la misma salida JSON."""
    doc = _make_boe_doc(
        norma=norma,
        doc_id=doc_id,
        short_label=short_label,
        fecha_aplicacion=fecha_ap,
    )
    path = FIXTURES_DIR / fixture_name
    first = parse_boe(path, doc)
    second = parse_boe(path, doc)
    assert first == second
    assert first.model_dump_json() == second.model_dump_json()


def test_vacatio_legis_descarta_version_futura(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """[P1-1] Descarta versiones futuras; si todas lo son, usa la más antigua con aviso."""
    xml_path = tmp_path / "vacatio.xml"
    xml_path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<response><data>
  <metadatos><identificador>BOE-A-2026-22720</identificador></metadatos>
  <texto>
    <bloque id="n1" tipo="precepto" titulo="Norma 1. Vigencia">
      <version id_norma="BOE-A-2026-22720" fecha_publicacion="20240101" fecha_vigencia="20240115">
        <p class="articulo">Norma 1. Vigencia.</p>
        <p class="parrafo">1. Redacción vigente en 2026.</p>
      </version>
      <version id_norma="BOE-A-2099-99999" fecha_publicacion="20990101" fecha_vigencia="20990101">
        <p class="articulo">Norma 1. Vigencia.</p>
        <p class="parrafo">1. Redacción futura en vacatio legis.</p>
      </version>
    </bloque>
    <bloque id="n2" tipo="precepto" titulo="Norma 2. Solo futura">
      <version id_norma="BOE-A-2099-99998" fecha_publicacion="20980601" fecha_vigencia="20980701">
        <p class="articulo">Norma 2. Solo futura.</p>
        <p class="parrafo">1. Primera versión futura.</p>
      </version>
      <version id_norma="BOE-A-2099-99999" fecha_publicacion="20990101" fecha_vigencia="20990101">
        <p class="articulo">Norma 2. Solo futura.</p>
        <p class="parrafo">1. Segunda versión futura.</p>
      </version>
    </bloque>
  </texto>
</data></response>""",
        encoding="utf-8",
    )
    doc = _make_boe_doc(
        norma=Norma.BDE_CIRCULAR_1_2026,
        doc_id="BOE-A-2026-22720",
        short_label="CBE 1/2026",
        fecha_aplicacion=date(2024, 1, 15),
    )

    with caplog.at_level("WARNING", logger="finrag.ingest.boe_parser"):
        result = parse_boe(xml_path, doc, as_of=date(2026, 11, 30))

    assert [u.unit_id for u in result.units] == ["norma-1", "norma-2"]
    assert result.units[0].fecha_vigencia == date(2024, 1, 15)
    assert "Redacción vigente en 2026" in result.units[0].text
    assert "vacatio legis" not in result.units[0].text
    assert result.units[1].fecha_vigencia == date(2098, 7, 1)
    assert "Primera versión futura" in result.units[1].text
    assert "versiones futuras" in caplog.text


def test_formulas_en_imagen_inserta_marcador_y_registra_en_summary(tmp_path: Path) -> None:
    """[P2-2] Párrafos imagen insertan el marcador literal y se registran en ingest_summary.json."""
    from finrag.ingest.boe_parser import IMAGE_FORMULA_PLACEHOLDER
    from finrag.ingest.chunker import chunk_document
    from finrag.ingest.pipeline import SUMMARY_FILENAME, write_processed_outputs
    from finrag.ingest.stats import DocVersion

    xml_path = tmp_path / "imagen.xml"
    xml_path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<response><data>
  <metadatos><identificador>BOE-A-2016-1238</identificador></metadatos>
  <texto>
    <bloque id="n8" tipo="precepto" titulo="Norma 8. Cálculo">
      <version id_norma="BOE-A-2016-1238" fecha_publicacion="20220112" fecha_vigencia="20220112">
        <p class="articulo">Norma 8. Cálculo.</p>
        <p class="parrafo">1. La fórmula aplicable es:</p>
        <p class="imagen"><img src="formula.png"/></p>
      </version>
    </bloque>
  </texto>
</data></response>""",
        encoding="utf-8",
    )
    doc = _make_boe_doc(
        norma=Norma.BDE_CIRCULAR_2_2016,
        doc_id="BOE-A-2016-1238",
        short_label="CBE 2/2016",
        fecha_aplicacion=date(2016, 2, 10),
    )

    result = parse_boe(xml_path, doc, as_of=date(2026, 11, 30))
    assert IMAGE_FORMULA_PLACEHOLDER in result.units[0].text

    class _WordCounter:
        def count(self, text: str) -> int:
            return len(text.split())

    from finrag.ingest.pipeline import DocBuild

    chunks = chunk_document(result, doc, _WordCounter(), max_tokens=400)
    build = DocBuild(
        doc=doc,
        version=DocVersion(
            tipo="consolidado",
            version_date=date(2022, 1, 12),
            fecha_vigencia=date(2022, 1, 12),
        ),
        result=result,
        chunks=chunks,
    )
    processed = tmp_path / "processed"
    write_processed_outputs(
        [build],
        processed_dir=processed,
        stats_path=tmp_path / "STATS.md",
        catalog=[doc],
    )
    import json

    summary = json.loads((processed / SUMMARY_FILENAME).read_text(encoding="utf-8"))
    assert summary["formulas_en_imagen"] == ["BOE-A-2016-1238:norma-8"]
    assert summary["documentos"][0]["formulas_en_imagen"] == ["norma-8"]
