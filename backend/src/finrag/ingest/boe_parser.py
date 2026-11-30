"""Parser estructural para textos consolidados del BOE (Circulares del Banco de España).

Soporta el esquema XML de la API de legislación consolidada del BOE
(``<response><data><texto><bloque tipo=...><version ...>``) y produce un ``ParseResult``
determinista conforme a ``finrag.ingest.units``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from lxml import etree

from finrag.contracts.legal import LegalDocument, SourceFormat, UnitType
from finrag.ingest._boe_ordinals import (
    match_derogation_marker,
    normalize_norma_number,
    normalize_whitespace,
    slugify_kebab,
    strip_accents,
)
from finrag.ingest.units import ParsedParagraph, ParsedUnit, ParseResult, SkippedUnit

logger = logging.getLogger(__name__)

_IGNORED_BLOCK_TYPES = frozenset({"nota_inicial", "preambulo", "firma"})
_IGNORED_PARAGRAPH_CLASSES = frozenset({"nota_pie", "nota_pie_2"})
_IMAGE_PARAGRAPH_CLASSES = frozenset({"imagen", "imagen_girada"})
IMAGE_FORMULA_PLACEHOLDER = "[Fórmula publicada como imagen: consultar el texto oficial en el BOE]"

_YYYYMMDD_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

_DISPOSICION_TITLE_RE = re.compile(
    r"^Disposici[oó]n\s+"
    r"(?P<rest>(?:adicional|transitoria|derogatoria|final)"
    r"(?:\s+(?:[a-záéíóúñ]+(?:\s+[a-záéíóúñ]+)?|\d+(?:\s+(?:bis|ter|quater))?"
    r"(?:\s*[.ºª°]+)?))?)"
    r"(?:\s*[.:]\s*|\s+)?(?P<heading>.*)$",
    re.IGNORECASE,
)
_NORMA_TITLE_RE = re.compile(
    r"^Norma\s+"
    r"(?P<num>(?:\d+(?:\s*[.ºª°]+)?|[a-záéíóúñ]+(?:\s+[a-záéíóúñ]+)*)"
    r"(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies))?)"
    r"(?:\s*[.:]\s*|\s+)?(?P<heading>.*)$",
    re.IGNORECASE,
)
_NUMERIC_HEADING_RE = re.compile(
    r"^(?P<num>\d+(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies))?"
    r"(?:\s*[.ºª°]+)?)\s*[.:]\s*(?P<heading>.*)$",
    re.IGNORECASE,
)
_APARTADO_START_RE = re.compile(
    r"^(?P<num>\d{1,3})(?P<suffix>\s+(?:bis|ter|quater|quinquies|sexies|septies))?\.(?:\s+|$)",
    re.IGNORECASE,
)
_SUFFIX_NORM_RE = re.compile(r"\s+")


class BOEParseError(ValueError):
    """Error estructural al parsear un XML consolidado del BOE."""


@dataclass
class _HierarchyState:
    """Contexto jerárquico acumulado al recorrer los bloques del documento."""

    titulo: str | None = None
    capitulo: str | None = None
    seccion: str | None = None


@dataclass(frozen=True)
class _PreceptoIdentity:
    """Identidad normalizada de un bloque ``precepto`` (Norma o Disposición)."""

    unit_type: UnitType
    unit_id: str
    articulo: str | None
    fallback_heading: str | None
    is_derogatory_disposition: bool


def _parse_boe_date(raw: str | None) -> date | None:
    if not raw:
        return None
    cleaned = raw.strip()
    m_compact = _YYYYMMDD_RE.fullmatch(cleaned)
    if m_compact:
        return date(int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3)))
    m_iso = _ISO_DATE_RE.fullmatch(cleaned)
    if m_iso:
        return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
    return None


def _select_latest_version(
    bloque: etree._Element,
    default_date: date,
    *,
    as_of: date,
) -> tuple[etree._Element, date, bool]:
    """Selecciona la ``<version>`` vigente a ``as_of`` sin asumir el orden del XML.

    Descarta las versiones con ``fecha_vigencia > as_of`` (*vacatio legis*). Si todas las
    versiones son futuras respecto a ``as_of``, selecciona la más antigua y registra un aviso.
    """
    versions = bloque.findall("version")
    if not versions:
        block_ref = bloque.get("id") or bloque.get("titulo")
        raise BOEParseError(f"El bloque '{block_ref}' no contiene elementos <version>.")

    def _sort_key(item: tuple[int, etree._Element]) -> tuple[date, str, int]:
        idx, ver = item
        parsed_fv = _parse_boe_date(ver.get("fecha_vigencia"))
        pub = (ver.get("fecha_publicacion") or "").strip()
        return (parsed_fv or date.min, pub, idx)

    eligible: list[tuple[int, etree._Element]] = []
    for idx, ver in enumerate(versions):
        parsed_fv = _parse_boe_date(ver.get("fecha_vigencia"))
        if parsed_fv is not None and parsed_fv > as_of:
            continue
        eligible.append((idx, ver))

    if eligible:
        _, latest = max(eligible, key=_sort_key)
    else:
        _, latest = min(enumerate(versions), key=_sort_key)
        logger.warning(
            "Bloque '%s' solo tiene versiones futuras respecto a %s; usando la más antigua (%s).",
            bloque.get("id") or bloque.get("titulo"),
            as_of,
            latest.get("fecha_vigencia"),
        )

    parsed_date = _parse_boe_date(latest.get("fecha_vigencia"))
    if parsed_date is None:
        logger.warning(
            "Bloque '%s' sin fecha_vigencia válida (%r); usando fecha_aplicacion %s.",
            bloque.get("id") or bloque.get("titulo"),
            latest.get("fecha_vigencia"),
            default_date,
        )
        parsed_date = default_date
    return latest, parsed_date, len(versions) > 1


def _element_text(element: etree._Element) -> str:
    """Extrae texto normalizado de un elemento ignorando notas al pie anidadas."""
    parts: list[str] = []

    def _walk(node: etree._Element) -> None:
        cls = (node.get("class") or "").strip()
        if node is not element and (node.tag == "blockquote" or cls in _IGNORED_PARAGRAPH_CLASSES):
            if node.tail:
                parts.append(node.tail)
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            _walk(child)
        if node is not element and node.tail:
            parts.append(node.tail)

    _walk(element)
    return normalize_whitespace("".join(parts))


def _table_to_text(table: etree._Element) -> str:
    """Convierte una tabla BOE (``cuerpo_tabla_*`` / ``cabeza_tabla``) a texto plano por filas."""
    lines: list[str] = []
    caption = table.find("caption")
    if caption is not None:
        cap_text = _element_text(caption)
        if cap_text:
            lines.append(cap_text)

    for tr in table.xpath(".//tr"):
        cells = [_element_text(cell) for cell in tr if cell.tag in ("th", "td")]
        non_empty = [cell for cell in cells if cell]
        if non_empty:
            lines.append(" | ".join(non_empty))

    return "\n".join(lines)


def _format_heading_parts(num: str | None, tit: str | None, fallback: str | None) -> str | None:
    if num and tit:
        return f"{num} — {tit}"
    return num or tit or fallback


def _is_anexo_encabezado(version_el: etree._Element, titulo_attr: str | None) -> bool:
    if titulo_attr:
        head_ascii = strip_accents(titulo_attr).upper()
        if head_ascii.startswith(("ANEJO", "ANEXO")):
            return True
    return any(
        el.tag == "p" and (el.get("class") or "").strip() == "anexo_num" for el in version_el
    )


def _update_hierarchy(
    bloque: etree._Element,
    version_el: etree._Element,
    state: _HierarchyState,
) -> SkippedUnit | None:
    """Actualiza el estado jerárquico o devuelve ``SkippedUnit`` si el encabezado es un anexo."""
    titulo_attr = normalize_whitespace(bloque.get("titulo") or "") or None
    if _is_anexo_encabezado(version_el, titulo_attr):
        raw_id = titulo_attr or bloque.get("id") or "anexo"
        return SkippedUnit(unit_id=slugify_kebab(raw_id), reason="anexo excluido")

    paragraphs_by_class: dict[str, str] = {}
    for el in version_el:
        if el.tag != "p":
            continue
        cls = (el.get("class") or "").strip()
        if cls in _IGNORED_PARAGRAPH_CLASSES:
            continue
        text = _element_text(el)
        if text and cls and cls not in paragraphs_by_class:
            paragraphs_by_class[cls] = text

    title_ascii = strip_accents(titulo_attr or "").upper()

    if "titulo_num" in paragraphs_by_class or title_ascii.startswith("TITULO"):
        state.titulo = _format_heading_parts(
            paragraphs_by_class.get("titulo_num"),
            paragraphs_by_class.get("titulo_tit"),
            titulo_attr,
        )
        state.capitulo = None
        state.seccion = None
        return None

    if "capitulo_num" in paragraphs_by_class or title_ascii.startswith("CAPITULO"):
        cap_num = paragraphs_by_class.get("capitulo_num")
        # Conserva el tilde de bloque/@titulo cuando el párrafo omite la tilde ("CAPITULO 11").
        if (
            titulo_attr
            and cap_num
            and strip_accents(titulo_attr).upper() == strip_accents(cap_num).upper()
        ):
            cap_num = titulo_attr
        state.capitulo = _format_heading_parts(
            cap_num,
            paragraphs_by_class.get("capitulo_tit"),
            titulo_attr,
        )
        state.seccion = None
        return None

    if "seccion" in paragraphs_by_class or title_ascii.startswith("SECCION"):
        sec_text = paragraphs_by_class.get("seccion")
        if sec_text:
            state.seccion = sec_text
        else:
            state.seccion = _format_heading_parts(
                paragraphs_by_class.get("seccion_num"),
                paragraphs_by_class.get("seccion_tit"),
                titulo_attr,
            )
        return None

    logger.warning("Encabezado no clasificado en jerarquía: %r", titulo_attr)
    return None


def _clean_rubric(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = normalize_whitespace(raw).rstrip(".:").strip()
    return cleaned or None


def _classify_precepto(raw_title: str) -> _PreceptoIdentity:
    """Clasifica un bloque ``precepto`` como ``NORMA`` o ``DISPOSICION`` y normaliza su ID."""
    cleaned = normalize_whitespace(raw_title)
    disp_match = _DISPOSICION_TITLE_RE.fullmatch(cleaned)
    if disp_match:
        rest = disp_match.group("rest").strip()
        heading = _clean_rubric(disp_match.group("heading"))
        unit_id = f"disp-{slugify_kebab(rest)}"
        is_derogatory = strip_accents(rest).lower().startswith("derogatoria")
        return _PreceptoIdentity(
            unit_type=UnitType.DISPOSICION,
            unit_id=unit_id,
            articulo=None,
            fallback_heading=heading,
            is_derogatory_disposition=is_derogatory,
        )

    norma_match = _NORMA_TITLE_RE.fullmatch(cleaned)
    if norma_match:
        num_raw = norma_match.group("num").strip()
        heading = _clean_rubric(norma_match.group("heading"))
        # Si el título trae rúbrica tras un espacio sin punto/dos puntos sería raro, pero
        # si viene "Norma 1. Definiciones" ya lo separa `heading`.
        articulo = normalize_norma_number(num_raw)
        return _PreceptoIdentity(
            unit_type=UnitType.NORMA,
            unit_id=f"norma-{slugify_kebab(articulo)}",
            articulo=articulo,
            fallback_heading=heading,
            is_derogatory_disposition=False,
        )

    num_match = _NUMERIC_HEADING_RE.fullmatch(cleaned)
    if num_match:
        articulo = normalize_norma_number(num_match.group("num"))
        heading = _clean_rubric(num_match.group("heading"))
        return _PreceptoIdentity(
            unit_type=UnitType.NORMA,
            unit_id=f"norma-{slugify_kebab(articulo)}",
            articulo=articulo,
            fallback_heading=heading,
            is_derogatory_disposition=False,
        )

    raise BOEParseError(f"Título de precepto BOE no reconocido: {raw_title!r}")


def _extract_rubric_from_articulo_p(text: str, unit_type: UnitType) -> str | None:
    cleaned = normalize_whitespace(text)
    if unit_type is UnitType.DISPOSICION:
        match = _DISPOSICION_TITLE_RE.fullmatch(cleaned)
        if match:
            return _clean_rubric(match.group("heading"))
        return None

    match = _NORMA_TITLE_RE.fullmatch(cleaned)
    if match:
        return _clean_rubric(match.group("heading"))

    num_match = _NUMERIC_HEADING_RE.fullmatch(cleaned)
    if num_match:
        return _clean_rubric(num_match.group("heading"))

    return None


def _extract_heading_and_body(
    version_el: etree._Element,
    identity: _PreceptoIdentity,
    block_label: str,
) -> tuple[str | None, list[str]]:
    """Extrae la rúbrica (``heading``) y los bloques textuales del cuerpo de una ``<version>``."""
    heading: str | None = identity.fallback_heading
    body_blocks: list[str] = []
    heading_consumed = False

    for el in version_el:
        if el.tag == "blockquote":
            continue
        if el.tag == "table":
            table_text = _table_to_text(el)
            if table_text:
                body_blocks.append(table_text)
            continue
        if el.tag != "p":
            text = _element_text(el)
            if text:
                body_blocks.append(text)
            continue

        cls = (el.get("class") or "").strip()
        if cls in _IGNORED_PARAGRAPH_CLASSES:
            continue
        if cls in _IMAGE_PARAGRAPH_CLASSES:
            logger.warning(
                "Bloque '%s' contiene párrafo gráfico (%s); insertando marcador literal.",
                block_label,
                cls,
            )
            text = _element_text(el)
            body_blocks.append(
                f"{text} {IMAGE_FORMULA_PLACEHOLDER}" if text else IMAGE_FORMULA_PLACEHOLDER
            )
            continue

        text = _element_text(el)
        if not text:
            continue

        if cls == "articulo" and not heading_consumed:
            extracted = _extract_rubric_from_articulo_p(text, identity.unit_type)
            if extracted is not None:
                heading = extracted
            heading_consumed = True
            continue

        body_blocks.append(text)

    return heading, body_blocks


def _group_paragraphs(body_blocks: list[str]) -> list[ParsedParagraph]:
    """Agrupa párrafos en apartados numerados (``1.``, ``1 bis.``) o párrafos sin numerar."""
    paragraphs: list[ParsedParagraph] = []
    current_label: str | None = None
    current_parts: list[str] = []

    def _flush_current() -> None:
        nonlocal current_label, current_parts
        if current_label is not None and current_parts:
            paragraphs.append(ParsedParagraph(label=current_label, text="\n".join(current_parts)))
        current_label = None
        current_parts = []

    for block in body_blocks:
        match = _APARTADO_START_RE.match(block)
        if match:
            base_num = int(match.group("num"))
            if 1 <= base_num <= 200:
                _flush_current()
                suffix = match.group("suffix")
                if suffix:
                    norm_suffix = _SUFFIX_NORM_RE.sub("", suffix).lower()
                    current_label = f"{base_num} {norm_suffix}"
                else:
                    current_label = str(base_num)
                current_parts = [block]
                continue

        if current_label is not None:
            current_parts.append(block)
        else:
            paragraphs.append(ParsedParagraph(label=None, text=block))

    _flush_current()
    return paragraphs


def parse_boe(path: Path, doc: LegalDocument, *, as_of: date | None = None) -> ParseResult:
    """Parsea un XML consolidado del BOE y devuelve las unidades estructurales vigentes.

    Args:
        path: Ruta local al archivo XML consolidado descargado de la API del BOE.
        doc: Entrada oficial del catálogo correspondiente al documento.
        as_of: Fecha de referencia para descartar versiones futuras (*vacatio legis*).
            Por defecto ``date.today()``.

    Returns:
        ``ParseResult`` con las unidades vigentes en orden de aparición y el registro de
        unidades excluidas (anexos y bloques derogados o suprimidos).
    """
    effective_as_of = as_of if as_of is not None else date.today()
    if doc.source_format is not SourceFormat.BOE_XML:
        raise ValueError(
            f"parse_boe requiere source_format='boe_xml', recibido '{doc.source_format.value}'."
        )
    if not path.is_file():
        raise FileNotFoundError(f"No existe el archivo XML del BOE: '{path}'.")

    xml_parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    try:
        root = etree.parse(str(path), xml_parser).getroot()
    except etree.XMLSyntaxError as exc:
        raise BOEParseError(f"XML inválido en '{path}': {exc}") from exc

    xml_doc_id = normalize_whitespace(root.findtext(".//metadatos/identificador") or "")
    if xml_doc_id and xml_doc_id != doc.doc_id:
        logger.warning(
            "El identificador XML (%s) difiere de doc.doc_id (%s) en '%s'.",
            xml_doc_id,
            doc.doc_id,
            path,
        )

    bloques = root.xpath(".//texto/bloque")
    if not bloques:
        raise BOEParseError(f"El XML '{path}' no contiene bloques <texto><bloque> consolidados.")

    state = _HierarchyState()
    units: list[ParsedUnit] = []
    skipped: list[SkippedUnit] = []
    seen_unit_ids: set[str] = set()
    source_order = 0
    multiversion_resolved = 0

    for bloque in bloques:
        tipo = (bloque.get("tipo") or "").strip().lower()
        if tipo in _IGNORED_BLOCK_TYPES:
            continue

        version_el, fecha_vigencia, is_multiversion = _select_latest_version(
            bloque, doc.fecha_aplicacion, as_of=effective_as_of
        )
        if is_multiversion:
            multiversion_resolved += 1

        if tipo == "encabezado":
            skipped_anexo = _update_hierarchy(bloque, version_el, state)
            if skipped_anexo is not None:
                skipped.append(skipped_anexo)
            continue

        if tipo != "precepto":
            logger.warning(
                "Tipo de bloque BOE desconocido %r (id=%r); se omite.",
                tipo,
                bloque.get("id"),
            )
            continue

        raw_title = normalize_whitespace(bloque.get("titulo") or "")
        if not raw_title:
            first_art = version_el.find("p[@class='articulo']")
            raw_title = _element_text(first_art) if first_art is not None else ""
        if not raw_title:
            raise BOEParseError(
                f"Bloque precepto sin título en '{path}' (id={bloque.get('id')!r})."
            )

        identity = _classify_precepto(raw_title)
        heading, body_blocks = _extract_heading_and_body(version_el, identity, raw_title)

        derogation_candidate = " ".join(body_blocks) if body_blocks else (heading or "")
        derogated_marker = match_derogation_marker(
            derogation_candidate,
            is_derogatory_disposition=identity.is_derogatory_disposition,
        )
        if derogated_marker is not None:
            logger.info(
                "Unidad excluida por derogación/supresión en %s: %s (%s)",
                doc.doc_id,
                identity.unit_id,
                derogated_marker,
            )
            skipped.append(
                SkippedUnit(unit_id=identity.unit_id, reason=f"derogada: {derogated_marker}")
            )
            continue

        if not body_blocks:
            logger.warning(
                "Bloque precepto sin contenido textual en %s: %s",
                doc.doc_id,
                identity.unit_id,
            )
            skipped.append(SkippedUnit(unit_id=identity.unit_id, reason="derogada: sin contenido"))
            continue

        if identity.unit_id in seen_unit_ids:
            raise BOEParseError(
                f"unit_id duplicado '{identity.unit_id}' en '{path}' (bloque {raw_title!r})."
            )
        seen_unit_ids.add(identity.unit_id)

        paragraphs = _group_paragraphs(body_blocks)
        is_disposicion = identity.unit_type is UnitType.DISPOSICION
        units.append(
            ParsedUnit(
                doc_id=doc.doc_id,
                norma=doc.norma,
                unit_type=identity.unit_type,
                unit_id=identity.unit_id,
                articulo=identity.articulo,
                heading=heading,
                titulo=None if is_disposicion else state.titulo,
                capitulo=None if is_disposicion else state.capitulo,
                seccion=None if is_disposicion else state.seccion,
                paragraphs=paragraphs,
                fecha_vigencia=fecha_vigencia,
                source_order=source_order,
            )
        )
        source_order += 1

    logger.info(
        "BOE %s parseado: %d unidades (%d bloques multi-versión resueltos, %d excluidos).",
        doc.doc_id,
        len(units),
        multiversion_resolved,
        len(skipped),
    )
    return ParseResult(doc_id=doc.doc_id, units=units, skipped=skipped)
