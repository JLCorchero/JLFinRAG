"""Comprueba que los fixtures offline de los parsers existen, están bien formados y
contienen lo que dice el README (T1.5)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from lxml import etree
from lxml import html as lxml_html

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "parsers"
HTML_FIXTURES = [
    "eurlex_original_dora.html",
    "eurlex_consolidado_ai_act.html",
    "eurlex_original_rts.html",
]
XML_FIXTURES = [
    "boe_consolidado_2_2016.xml",
    "boe_consolidado_5_2012.xml",
    "boe_consolidado_1_2026.xml",
]
MAX_BYTES = 150 * 1024
NBSP = "\u00a0"


def _html(name: str):
    return lxml_html.parse(str(FIXTURES / name)).getroot()


def _xml(name: str):
    return etree.parse(str(FIXTURES / name)).getroot()


def _ids(root, id_: str) -> list:
    return root.xpath("//*[@id=$i]", i=id_)


def _bloques(root) -> list:
    return root.xpath("//texto/bloque")


def _versiones(bloque) -> list[str]:
    return [v.get("fecha_vigencia") for v in bloque.findall("version")]


def _apartados(elemento) -> list[str]:
    """Etiquetas de apartado (`<span class="no-parag">`) normalizadas: NBSP → espacio."""
    return [
        s.text_content().replace(NBSP, " ").strip()
        for s in elemento.xpath('.//span[@class="no-parag"]')
    ]


@pytest.mark.parametrize("name", HTML_FIXTURES + XML_FIXTURES)
def test_fixture_existe_y_pesa_menos_de_150_kb(name: str) -> None:
    """Cada fixture existe y es ligero (< 150 KB)."""
    path = FIXTURES / name
    assert path.is_file(), f"falta el fixture {name}"
    assert path.stat().st_size < MAX_BYTES


@pytest.mark.parametrize("name", HTML_FIXTURES)
def test_html_bien_formado(name: str) -> None:
    """Los HTML se parsean con lxml.html y son XML bien formado (strict)."""
    assert _html(name) is not None
    etree.parse(str(FIXTURES / name), etree.XMLParser(recover=False))


@pytest.mark.parametrize("name", XML_FIXTURES)
def test_xml_bien_formado(name: str) -> None:
    """Los XML del BOE se parsean con lxml.etree sin errores."""
    assert _xml(name).tag == "response"


# --- EUR-Lex original (oj-), DORA ---------------------------------------------------------


def test_dora_incluye_articulos_clave_y_considerando() -> None:
    """DORA: arts. 1, 17-19 y 28, considerando 1 y capítulos III y V, cada id una sola vez."""
    root = _html("eurlex_original_dora.html")
    for id_ in [
        "rct_1",
        "cpt_I",
        "art_1",
        "cpt_III",
        "art_17",
        "art_18",
        "art_19",
        "cpt_V",
        "art_28",
    ]:
        assert len(_ids(root, id_)) == 1, id_


def test_dora_art19_tiene_apartados_y_letras() -> None:
    """DORA art. 19: 8 apartados (019.001-019.008), letras a) y título oj-ti-art."""
    root = _html("eurlex_original_dora.html")
    art19 = _ids(root, "art_19")[0]
    assert [e.get("id") for e in art19.xpath('.//*[starts-with(@id, "019.")]')] == [
        f"019.00{n}" for n in range(1, 9)
    ]
    assert art19.xpath('.//p[normalize-space()="a)"]'), "faltan letras en el art. 19"
    titulo = art19.xpath('.//p[@class="oj-ti-art"]')[0].text_content().replace(NBSP, " ")
    assert titulo.strip() == "Artículo 19"


def test_dora_art28_es_largo_con_diez_apartados() -> None:
    """DORA art. 28 completo: 10 apartados (028.001-028.010)."""
    root = _html("eurlex_original_dora.html")
    art28 = _ids(root, "art_28")[0]
    ids = [e.get("id") for e in art28.xpath('.//*[starts-with(@id, "028.")]')]
    assert ids == [f"028.{n:03d}" for n in range(1, 11)]


# --- EUR-Lex consolidado (eli-subdivision), AI Act -----------------------------------------


def test_ai_act_incluye_art5_art6_y_anexo_iii() -> None:
    """AI Act consolidado: art. 5, art. 6 y Anexo III, con título de versión consolidada."""
    root = _html("eurlex_consolidado_ai_act.html")
    assert "27.07.2026" in root.find(".//title").text
    assert _ids(root, "art_5") and _ids(root, "art_6") and _ids(root, "anx_III")
    anexo = _ids(root, "anx_III")[0]
    assert "ANEXO III" in anexo.text_content().replace(NBSP, " ")


def test_ai_act_apartados_con_bis_ter_y_nbsp() -> None:
    """AI Act: etiquetas con NBSP y sufijos «1 bis»/«1 ter»; art. 5 tiene 8 apartados base."""
    root = _html("eurlex_consolidado_ai_act.html")
    etiquetas = _apartados(_ids(root, "art_5")[0])
    assert [e for e in etiquetas if re.fullmatch(r"\d+\.", e)] == [f"{n}." for n in range(1, 9)]
    assert any(re.fullmatch(r"1 bis\.", e) for e in etiquetas)
    assert any(re.fullmatch(r"1 ter\.", e) for e in etiquetas)


# --- EUR-Lex original RTS (oj-), 2024/1772 -------------------------------------------------


def test_rts_incluye_dos_articulos_con_apartados() -> None:
    """RTS 2024/1772 (oj-): art. 1 con 5 apartados y art. 2 con 2 apartados."""
    root = _html("eurlex_original_rts.html")
    art1, art2 = _ids(root, "art_1")[0], _ids(root, "art_2")[0]
    assert [e.get("id") for e in art1.xpath('.//*[starts-with(@id, "001.")]')] == [
        f"001.00{n}" for n in range(1, 6)
    ]
    assert [e.get("id") for e in art2.xpath('.//*[starts-with(@id, "002.")]')] == [
        "002.001",
        "002.002",
    ]


# --- BOE consolidado: Circulares del Banco de España ---------------------------------------


def test_boe_2_2016_nota_encabezado_y_norma1_multiversion() -> None:
    """Circular 2/2016: nota_inicial, encabezado, Norma 1 con versión anterior y vigente."""
    root = _xml("boe_consolidado_2_2016.xml")
    tipos = {b.get("tipo") for b in _bloques(root)}
    assert {"nota_inicial", "encabezado", "precepto"} <= tipos
    norma1 = next(b for b in _bloques(root) if b.get("titulo") == "Norma 1")
    versiones = _versiones(norma1)
    assert len(versiones) == 2 and versiones == sorted(versiones)
    assert versiones[0] == "20160210" and versiones[-1] == "20220407"


def test_boe_2_2016_bloque_multiversion_y_vigencia_previa() -> None:
    """Circular 2/2016: Norma 3 con dos versiones y Norma 70 con vigencia de una sola fecha."""
    root = _xml("boe_consolidado_2_2016.xml")
    por_id = {b.get("id"): b for b in _bloques(root)}
    assert _versiones(por_id["n3"]) == ["20160210", "20220112"]
    assert _versiones(por_id["n7-2"]) == ["20220112"]


def test_boe_5_2012_multiversion_con_apartados_y_variante_sin_numerar() -> None:
    """Circular 5/2012: encabezado, «Norma primera», «Norma quinta» (2 versiones, apartados
    numerados) y «Norma octava» (2 versiones, párrafos sin numerar: variante estructural)."""
    root = _xml("boe_consolidado_5_2012.xml")
    bloques = _bloques(root)
    titulos = [b.get("titulo") for b in bloques]
    assert "CAPÍTULO I" in titulos and "Norma primera" in titulos
    quinta = next(b for b in bloques if b.get("titulo") == "Norma quinta")
    assert len(_versiones(quinta)) == 2
    parrafos = [p.text or "" for p in quinta.xpath(".//p[@class='parrafo']")]
    assert sum(bool(re.match(r"\d+\. ", p)) for p in parrafos) >= 2
    octava = next(b for b in bloques if b.get("titulo") == "Norma octava")
    assert len(_versiones(octava)) == 2
    assert not any(re.match(r"\d+\. ", p.text or "") for p in octava.xpath(".//p"))


def test_boe_1_2026_sin_multiversion_con_norma_primera_segunda_y_anejo() -> None:
    """Circular 1/2026: sin bloques multi-versión; «Norma primera» con apartados y ANEJO."""
    root = _xml("boe_consolidado_1_2026.xml")
    bloques = _bloques(root)
    assert all(len(b.findall("version")) == 1 for b in bloques)
    titulos = [b.get("titulo") for b in bloques]
    assert "Norma primera" in titulos and "Norma segunda" in titulos
    assert any(b.get("tipo") == "encabezado" and b.get("titulo") == "ANEJO" for b in bloques)
