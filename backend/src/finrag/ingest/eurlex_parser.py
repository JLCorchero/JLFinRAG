"""Parser estructural de documentos EUR-Lex/Cellar en formato XHTML.

Soporta los dos marcados oficiales presentes en el corpus de FinRAG, detectados
por su estructura HTML y no por fecha:

- ``oj-`` (DOUE original anterior/posterior, p. ej. DORA, RTS 2024/1772, 2025/305):
  ``p.oj-ti-art``, ``div.eli-subdivision#art_N``, ``div#rct_N`` y listas en ``<table>``.
- ``CONVEX`` (textos consolidados y RTS 2024/1774): ``p.title-article-norm``,
  ``span.no-parag``, ``div.grid-container.grid-list``, ``div#anx_*`` y marcas ``p.modref``.

Produce una lista determinista de ``ParsedUnit`` conforme al contrato de
``finrag.ingest.units``.
"""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from pathlib import Path

from lxml import etree
from lxml import html as lxml_html

from finrag.contracts.legal import LegalDocument, SourceFormat, UnitType
from finrag.ingest.units import ParsedParagraph, ParsedUnit, ParseResult, SkippedUnit

_NBSP_CHARS = ("\u00a0", "\u202f", "\u2009")
_INVISIBLE_CHARS = ("\u00ad", "\u200b", "\ufeff")
_LATIN_SUFFIX_PATTERN = r"bis|ter|quater|quinquies|sexies|septies|octies|novies|decies"
_ARTICLE_PREFIX_RE = re.compile(r"^art[ií]culo\s*", re.IGNORECASE)
_APARTADO_DIV_PREFIX_RE = re.compile(
    rf"^(\d+(?:\s+(?:{_LATIN_SUFFIX_PATTERN}))?)\.\s+(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_APARTADO_LABEL_RE = re.compile(
    rf"^(\d+(?:\s+(?:{_LATIN_SUFFIX_PATTERN}))?)\.?$",
    re.IGNORECASE,
)
_LIST_LABEL_RE = re.compile(
    rf"^(?:"
    rf"[a-z](?:\s+(?:{_LATIN_SUFFIX_PATTERN}))?\)"
    rf"|[ivxlcdm]+\)"
    rf"|\d+(?:\s+(?:{_LATIN_SUFFIX_PATTERN}))?[.)]"
    rf"|\(\d+\)"
    rf"|[-•\u2013\u2014]"
    rf")$",
    re.IGNORECASE,
)
_MOD_MARKER_TEXT_RE = re.compile(r"^[▼►◄](?:[A-Z]\d*)?$")
_SPACE_RUN_RE = re.compile(r" {2,}")
_EMPTY_PARENS_RE = re.compile(r"\s*\(\s*\)")
_TITULO_HEADING_RE = re.compile(r"^t[ií]tulo\b", re.IGNORECASE)
_CAPITULO_HEADING_RE = re.compile(r"^cap[ií]tulo\b", re.IGNORECASE)
_SECCION_HEADING_RE = re.compile(r"^secci[oó]n\b", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


class EurlexMarkup(StrEnum):
    """Variantes de marcado XHTML emitidas por EUR-Lex/Cellar."""

    OJ = "oj"
    CONVEX = "convex"


class EurlexParseError(ValueError):
    """Error explícito al leer, detectar o parsear un documento EUR-Lex."""


def _has_class(element: etree._Element, class_name: str) -> bool:
    """Comprueba si ``element`` posee exactamente la clase CSS indicada."""
    raw = element.get("class")
    if not raw:
        return False
    return class_name in raw.split()


def _normalized_id(element: etree._Element) -> str:
    """Devuelve el atributo ``id`` normalizando NBSP y espacios."""
    raw = element.get("id") or ""
    for ch in _NBSP_CHARS:
        raw = raw.replace(ch, " ")
    return raw.strip()


def _normalize_inline(text: str) -> str:
    """Normaliza un fragmento de texto inline (NBSP, guiones de corte y espacios)."""
    for ch in _INVISIBLE_CHARS:
        text = text.replace(ch, "")
    for ch in _NBSP_CHARS:
        text = text.replace(ch, " ")
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = _EMPTY_PARENS_RE.sub("", text)
    return _SPACE_RUN_RE.sub(" ", text).strip()


def _slugify_id_part(raw: str) -> str:
    """Convierte un sufijo legal (p. ej. '4 bis' o 'III') en slug válido para ``UnitId``."""
    cleaned = _normalize_inline(raw).lower()
    slug = _NON_ALNUM_RE.sub("-", cleaned).strip("-")
    if not slug:
        raise EurlexParseError(f"No se pudo generar un identificador válido a partir de {raw!r}.")
    return slug


def _remove_preserving_tail(element: etree._Element) -> None:
    """Elimina un nodo del árbol XML conservando su ``tail`` en el texto adyacente."""
    parent = element.getparent()
    if parent is None:
        return
    tail = element.tail or ""
    if tail:
        prev = element.getprevious()
        if prev is not None:
            prev.tail = (prev.tail or "") + tail
        else:
            parent.text = (parent.text or "") + tail
    parent.remove(element)


def _strip_noise_elements(root: etree._Element, markup: EurlexMarkup) -> None:
    """Elimina notas al pie, marcas de modificación y nodos no textuales del árbol."""
    to_remove: list[etree._Element] = []

    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        tag = element.tag.lower()
        if tag in ("script", "style", "noscript", "hr"):
            to_remove.append(element)
            continue

        if markup is EurlexMarkup.OJ:
            el_id = element.get("id") or ""
            if (
                (tag == "a" and el_id.startswith("ntc"))
                or (tag == "span" and _has_class(element, "oj-note-tag"))
                or (tag == "p" and _has_class(element, "oj-note"))
            ):
                to_remove.append(element)
        else:
            el_id = element.get("id") or ""
            href = element.get("href") or ""
            if (
                (
                    tag == "p"
                    and (
                        _has_class(element, "modref")
                        or _has_class(element, "arrow")
                        or _has_class(element, "footnote")
                    )
                )
                or (tag == "div" and _has_class(element, "footnote"))
                or (
                    tag == "a"
                    and (
                        el_id.startswith("src.")
                        or href.startswith("#E")
                        or _MOD_MARKER_TEXT_RE.fullmatch(_normalize_inline(element.text_content()))
                    )
                )
            ):
                to_remove.append(element)
            elif tag == "span":
                txt = _normalize_inline(element.text_content())
                if _MOD_MARKER_TEXT_RE.fullmatch(txt):
                    to_remove.append(element)
                elif _has_class(element, "superscript"):
                    if txt.startswith("*"):
                        to_remove.append(element)
                    elif txt.isdigit():
                        # Preservar exponentes numéricos (p. ej. 10^25 FLOP en AI Act art. 51).
                        prev_text = ""
                        prev = element.getprevious()
                        if prev is not None:
                            prev_text = prev.tail or ""
                        elif element.getparent() is not None:
                            prev_text = element.getparent().text or ""
                        if prev_text.rstrip().endswith("10"):
                            element.text = f"^{txt}"
                        else:
                            to_remove.append(element)

    # Eliminar de hojas hacia arriba para no invalidar referencias de ancestros ya quitados.
    for element in reversed(to_remove):
        if element.getparent() is not None:
            _remove_preserving_tail(element)


def detect_eurlex_markup(root: etree._Element) -> EurlexMarkup:
    """Detecta el marcado del documento EUR-Lex por sus selectores de contenido."""
    has_oj = any(el.tag == "p" and _has_class(el, "oj-ti-art") for el in root.iter("p"))
    has_convex = any(
        (el.tag == "p" and _has_class(el, "title-article-norm"))
        or (el.tag == "p" and _has_class(el, "title-annex-1"))
        or (el.tag == "span" and _has_class(el, "no-parag"))
        or (el.tag == "div" and _has_class(el, "grid-container") and _has_class(el, "grid-list"))
        for el in root.iter()
    )

    if has_oj and has_convex:
        raise EurlexParseError(
            "Marcado EUR-Lex ambiguo: el documento mezcla marcadores 'oj-' y 'CONVEX'."
        )
    if has_oj:
        return EurlexMarkup.OJ
    if has_convex:
        return EurlexMarkup.CONVEX
    raise EurlexParseError(
        "Marcado EUR-Lex desconocido: no se encontraron marcadores 'oj-' "
        "(p.oj-ti-art) ni 'CONVEX' (p.title-article-norm, span.no-parag, div.grid-list)."
    )


def _load_html_root(path: Path) -> etree._Element:
    """Lee y parsea un archivo XHTML/HTML de EUR-Lex sin ejecutar red."""
    if not path.is_file():
        raise EurlexParseError(f"No existe el archivo EUR-Lex en '{path}'.")
    raw = path.read_bytes()
    if not raw.strip():
        raise EurlexParseError(f"El archivo EUR-Lex '{path}' está vacío.")
    try:
        parser = lxml_html.HTMLParser(encoding="utf-8")
        root = lxml_html.fromstring(raw, parser=parser)
    except etree.LxmlError as exc:
        raise EurlexParseError(f"Error al parsear XHTML en '{path}': {exc}") from exc
    if root is None:
        raise EurlexParseError(f"No se pudo construir el árbol HTML de '{path}'.")
    return root


def _extract_division_heading(div: etree._Element, markup: EurlexMarkup) -> tuple[str, str] | None:
    """Extrae ``(nivel, etiqueta_completa)`` si ``div`` abre un Título/Capítulo/Sección."""
    num_text = ""
    title_text = ""

    if markup is EurlexMarkup.OJ:
        for child in div:
            if not isinstance(child.tag, str):
                continue
            if child.tag == "p" and _has_class(child, "oj-ti-section-1"):
                num_text = _normalize_inline(child.text_content())
            elif child.tag == "div" and _has_class(child, "eli-title"):
                for sub in child:
                    if sub.tag == "p" and _has_class(sub, "oj-ti-section-2"):
                        title_text = _normalize_inline(sub.text_content())
                        break
    else:
        for child in div:
            if not isinstance(child.tag, str):
                continue
            if child.tag == "p" and _has_class(child, "title-division-1"):
                num_text = _normalize_inline(child.text_content())
            elif child.tag == "p" and _has_class(child, "title-division-2"):
                title_text = _normalize_inline(child.text_content())

    if not num_text:
        return None

    full_label = f"{num_text} — {title_text}" if title_text else num_text
    div_id = _normalized_id(div).split(".")[-1].lower()

    if _TITULO_HEADING_RE.match(num_text) or div_id.startswith("tis_"):
        return ("titulo", full_label)
    if _CAPITULO_HEADING_RE.match(num_text) or div_id.startswith("cpt_"):
        return ("capitulo", full_label)
    if _SECCION_HEADING_RE.match(num_text) or div_id.startswith("sct_"):
        return ("seccion", full_label)
    return None


def _is_list_table(table: etree._Element) -> bool:
    """Determina si una ``<table>`` representa un ítem de lista jurídica (etiqueta + texto)."""
    cols = table.xpath("./col | ./colgroup/col")
    widths = [col.get("width") for col in cols]
    if widths == ["4%", "96%"]:
        return True
    rows = table.xpath("./tbody/tr | ./tr")
    if len(rows) == 1:
        cells = rows[0].xpath("./td | ./th")
        if len(cells) == 2:
            first = _normalize_inline(cells[0].text_content())
            if _LIST_LABEL_RE.fullmatch(first):
                return True
    return False


def _render_block_lines(element: etree._Element) -> list[str]:
    """Convierte un elemento de contenido (``p``, ``table``, ``grid-list``, ``div``) en líneas."""
    if not isinstance(element.tag, str):
        return []
    tag = element.tag.lower()

    if tag == "p":
        txt = _normalize_inline(element.text_content())
        return [txt] if txt else []

    if tag == "table":
        return _render_table_lines(element)

    if tag == "div":
        if _has_class(element, "grid-container") and _has_class(element, "grid-list"):
            return _render_grid_list_lines(element)
        if _has_class(element, "norm"):
            children = [c for c in element if isinstance(c.tag, str)]
            if (
                len(children) >= 2
                and children[0].tag.lower() == "span"
                and _has_class(children[0], "no-parag")
            ):
                np_text = _normalize_inline(children[0].text_content())
                rest_lines: list[str] = []
                for sub in children[1:]:
                    rest_lines.extend(_render_block_lines(sub))
                if rest_lines:
                    return [f"{np_text} {rest_lines[0]}".strip(), *rest_lines[1:]]
                return [np_text] if np_text else []
        return _render_container_lines(element)

    txt = _normalize_inline(element.text_content())
    return [txt] if txt else []


def _render_container_lines(container: etree._Element) -> list[str]:
    """Renderiza hijos mixtos (texto inline + bloques) de un contenedor manteniendo el orden."""
    lines: list[str] = []
    inline_parts: list[str] = []

    def _flush_inline() -> None:
        if inline_parts:
            joined = _normalize_inline("".join(inline_parts))
            if joined:
                lines.append(joined)
            inline_parts.clear()

    if container.text:
        inline_parts.append(container.text)

    for child in container:
        if not isinstance(child.tag, str):
            continue
        ctag = child.tag.lower()
        if ctag in ("p", "div", "table"):
            _flush_inline()
            lines.extend(_render_block_lines(child))
            if child.tail:
                inline_parts.append(child.tail)
        else:
            inline_parts.append(child.text_content())
            if child.tail:
                inline_parts.append(child.tail)

    _flush_inline()
    return lines


def _render_labeled_container(label: str, body_container: etree._Element) -> list[str]:
    """Une una etiqueta de lista (p. ej. ``a)``) con el contenido de su columna derecha."""
    body_lines = _render_container_lines(body_container)
    if not body_lines:
        return [label] if label else []
    if label:
        return [f"{label} {body_lines[0]}", *body_lines[1:]]
    return body_lines


def _render_table_lines(table: etree._Element) -> list[str]:
    """Renderiza una ``<table>`` de lista ``oj-`` o una tabla de datos en líneas de texto."""
    rows = table.xpath("./tbody/tr | ./tr")
    if _is_list_table(table):
        lines: list[str] = []
        for row in rows:
            cells = row.xpath("./td | ./th")
            if len(cells) >= 2:
                label = _normalize_inline(cells[0].text_content())
                lines.extend(_render_labeled_container(label, cells[1]))
            elif len(cells) == 1:
                lines.extend(_render_container_lines(cells[0]))
        return lines

    # Tabla tabular (p. ej. anexos): celdas de fila separadas por ' | '.
    data_lines: list[str] = []
    for row in rows:
        cells = row.xpath("./td | ./th")
        cell_texts = [_normalize_inline(c.text_content()) for c in cells]
        non_empty = [t for t in cell_texts if t]
        if non_empty:
            data_lines.append(" | ".join(non_empty))
    return data_lines


def _render_grid_list_lines(grid: etree._Element) -> list[str]:
    """Renderiza un bloque ``div.grid-container.grid-list`` de CONVEX conservando su etiqueta."""
    col1: etree._Element | None = None
    col2: etree._Element | None = None
    for child in grid:
        if not isinstance(child.tag, str) or child.tag.lower() != "div":
            continue
        if _has_class(child, "grid-list-column-1"):
            col1 = child
        elif _has_class(child, "grid-list-column-2"):
            col2 = child

    if col1 is not None and col2 is not None:
        label = _normalize_inline(col1.text_content())
        return _render_labeled_container(label, col2)
    return _render_container_lines(grid)


def _normalize_apartado_label(raw_label: str) -> str | None:
    """Normaliza una etiqueta de apartado ('1.', '1 bis.' -> '1', '1 bis')."""
    cleaned = _normalize_inline(raw_label)
    match = _APARTADO_LABEL_RE.fullmatch(cleaned)
    if not match:
        return None
    return _SPACE_RUN_RE.sub(" ", match.group(1)).strip()


def _group_unnumbered_blocks(blocks: list[list[str]]) -> list[ParsedParagraph]:
    """Agrupa bloques sin número adjuntando listas o citas tras ':' al párrafo previo."""
    paragraphs: list[ParsedParagraph] = []
    current_lines: list[str] = []

    for block_lines in blocks:
        if not block_lines:
            continue
        first = block_lines[0]
        is_continuation = bool(
            current_lines
            and (
                current_lines[-1].endswith(":")
                or first.startswith("«")
                or (
                    _LIST_LABEL_RE.match(first.split(" ", 1)[0])
                    and not re.match(r"^\d+\.\s", first)
                )
            )
        )
        if is_continuation:
            current_lines.extend(block_lines)
        else:
            if current_lines:
                paragraphs.append(ParsedParagraph(label=None, text="\n".join(current_lines)))
            current_lines = list(block_lines)

    if current_lines:
        paragraphs.append(ParsedParagraph(label=None, text="\n".join(current_lines)))
    return paragraphs


def _extract_oj_article_paragraphs(art_div: etree._Element) -> list[ParsedParagraph]:
    """Extrae apartados y párrafos de un artículo con marcado ``oj-``."""
    paragraphs: list[ParsedParagraph] = []
    unnumbered_blocks: list[list[str]] = []

    def _flush_unnumbered() -> None:
        if unnumbered_blocks:
            paragraphs.extend(_group_unnumbered_blocks(unnumbered_blocks))
            unnumbered_blocks.clear()

    for child in art_div:
        if not isinstance(child.tag, str):
            continue
        tag = child.tag.lower()
        if tag == "p" and _has_class(child, "oj-ti-art"):
            continue
        if tag == "div" and _has_class(child, "eli-title"):
            continue

        if tag == "div":
            lines = _render_container_lines(child)
            if not lines:
                continue
            _flush_unnumbered()
            match = _APARTADO_DIV_PREFIX_RE.match(lines[0])
            if match:
                label = _SPACE_RUN_RE.sub(" ", match.group(1)).strip()
                first_line = f"{label}. {match.group(2).strip()}"
                full_text = "\n".join([first_line, *lines[1:]])
                paragraphs.append(ParsedParagraph(label=label, text=full_text))
            else:
                paragraphs.append(ParsedParagraph(label=None, text="\n".join(lines)))
        else:
            lines = _render_block_lines(child)
            if lines:
                unnumbered_blocks.append(lines)

    _flush_unnumbered()
    return paragraphs


def _extract_convex_article_paragraphs(art_div: etree._Element) -> list[ParsedParagraph]:
    """Extrae apartados y párrafos de un artículo con marcado ``CONVEX``."""
    paragraphs: list[ParsedParagraph] = []
    current_label: str | None = None
    current_lines: list[str] = []
    unnumbered_blocks: list[list[str]] = []

    def _flush_current_apartado() -> None:
        nonlocal current_label
        if current_lines:
            paragraphs.append(ParsedParagraph(label=current_label, text="\n".join(current_lines)))
            current_lines.clear()
        current_label = None

    for child in art_div:
        if not isinstance(child.tag, str):
            continue
        tag = child.tag.lower()
        if tag == "p" and _has_class(child, "title-article-norm"):
            continue
        if tag == "div" and _has_class(child, "eli-title"):
            continue

        no_parag_span: etree._Element | None = None
        if tag == "div" and _has_class(child, "norm"):
            for sub in child:
                if isinstance(sub.tag, str) and sub.tag == "span" and _has_class(sub, "no-parag"):
                    no_parag_span = sub
                    break

        if no_parag_span is not None:
            raw_np = _normalize_inline(no_parag_span.text_content())
            norm_label = _normalize_apartado_label(raw_np)
            if norm_label is not None:
                if unnumbered_blocks:
                    paragraphs.extend(_group_unnumbered_blocks(unnumbered_blocks))
                    unnumbered_blocks.clear()
                _flush_current_apartado()
                current_label = norm_label

                body_lines: list[str] = []
                for sub in child:
                    if sub is no_parag_span:
                        continue
                    body_lines.extend(_render_block_lines(sub))
                if body_lines:
                    current_lines.append(f"{norm_label}. {body_lines[0]}")
                    current_lines.extend(body_lines[1:])
                else:
                    current_lines.append(f"{norm_label}.")
                continue

        # Continuación de apartado activo (párrafos segundo/tercero, listas) o bloque sin número.
        block_lines = _render_block_lines(child)
        if not block_lines:
            continue
        if current_label is not None:
            current_lines.extend(block_lines)
        else:
            unnumbered_blocks.append(block_lines)

    _flush_current_apartado()
    if unnumbered_blocks:
        paragraphs.extend(_group_unnumbered_blocks(unnumbered_blocks))
    return paragraphs


def _parse_article(
    art_div: etree._Element,
    doc: LegalDocument,
    fecha_vigencia: date,
    markup: EurlexMarkup,
    hierarchy: tuple[str | None, str | None, str | None],
    source_order: int,
) -> ParsedUnit | SkippedUnit:
    """Construye un ``ParsedUnit`` de tipo ``UnitType.ARTICULO``."""
    raw_title = ""
    heading: str | None = None

    title_class = "oj-ti-art" if markup is EurlexMarkup.OJ else "title-article-norm"
    subtitle_class = "oj-sti-art" if markup is EurlexMarkup.OJ else "stitle-article-norm"

    for child in art_div:
        if not isinstance(child.tag, str):
            continue
        if child.tag == "p" and _has_class(child, title_class):
            raw_title = _normalize_inline(child.text_content())
        elif child.tag == "div" and _has_class(child, "eli-title"):
            for sub in child:
                if sub.tag == "p" and _has_class(sub, subtitle_class):
                    heading_val = _normalize_inline(sub.text_content())
                    heading = heading_val or None
                    break

    if not raw_title:
        raise EurlexParseError(
            f"Artículo sin cabecera '{title_class}' en '{_normalized_id(art_div)}'."
        )

    articulo_num = _ARTICLE_PREFIX_RE.sub("", raw_title).strip()
    if not articulo_num:
        raise EurlexParseError(f"Número de artículo vacío en '{raw_title}'.")

    unit_id = f"art-{_slugify_id_part(articulo_num)}"
    paragraphs = (
        _extract_oj_article_paragraphs(art_div)
        if markup is EurlexMarkup.OJ
        else _extract_convex_article_paragraphs(art_div)
    )
    if not paragraphs:
        return SkippedUnit(unit_id=unit_id, reason="Artículo sin contenido textual (suprimido)")

    titulo, capitulo, seccion = hierarchy
    return ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ARTICULO,
        unit_id=unit_id,
        articulo=articulo_num,
        heading=heading,
        titulo=titulo,
        capitulo=capitulo,
        seccion=seccion,
        paragraphs=paragraphs,
        fecha_vigencia=fecha_vigencia,
        source_order=source_order,
    )


def _parse_recital(
    rct_div: etree._Element,
    doc: LegalDocument,
    fecha_vigencia: date,
    source_order: int,
) -> ParsedUnit | SkippedUnit:
    """Construye un ``ParsedUnit`` de tipo ``UnitType.CONSIDERANDO``."""
    raw_id = _normalized_id(rct_div)
    suffix = raw_id[4:] if raw_id.startswith("rct_") else raw_id
    unit_id = f"cons-{_slugify_id_part(suffix)}"

    lines = _render_container_lines(rct_div)
    if not lines:
        return SkippedUnit(unit_id=unit_id, reason="Considerando vacío")

    # El formato estándar EUR-Lex sitúa '(N)' en una celda y los párrafos en la siguiente.
    if len(lines) >= 2 and re.fullmatch(r"\(\d+[a-z]*\)", lines[0]):
        merged_first = f"{lines[0]} {lines[1]}"
        text_lines = [merged_first, *lines[2:]]
    else:
        text_lines = lines

    paragraphs = [ParsedParagraph(label=None, text=line) for line in text_lines]
    return ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.CONSIDERANDO,
        unit_id=unit_id,
        articulo=None,
        heading=None,
        titulo=None,
        capitulo=None,
        seccion=None,
        paragraphs=paragraphs,
        fecha_vigencia=fecha_vigencia,
        source_order=source_order,
    )


def _extract_annex_heading_and_body(
    anx_div: etree._Element, markup: EurlexMarkup
) -> tuple[str | None, list[ParsedParagraph]]:
    """Extrae rúbrica y párrafos de un anexo (CONVEX u ``oj-``)."""
    heading: str | None = None
    seen_title_1 = False
    paragraphs: list[ParsedParagraph] = []
    unnumbered_blocks: list[list[str]] = []

    def _flush_unnumbered() -> None:
        if unnumbered_blocks:
            paragraphs.extend(_group_unnumbered_blocks(unnumbered_blocks))
            unnumbered_blocks.clear()

    title_1_cls = "oj-doc-ti" if markup is EurlexMarkup.OJ else "title-annex-1"
    title_2_cls = "oj-ti-tbl" if markup is EurlexMarkup.OJ else "title-annex-2"

    for child in anx_div:
        if not isinstance(child.tag, str):
            continue
        tag = child.tag.lower()

        if tag == "p" and _has_class(child, title_1_cls):
            txt = _normalize_inline(child.text_content())
            if not seen_title_1:
                seen_title_1 = True
            elif txt and heading is None:
                heading = txt
            continue

        if tag == "p" and _has_class(child, title_2_cls):
            txt = _normalize_inline(child.text_content())
            if txt and heading is None:
                heading = txt
                continue

        if (
            markup is EurlexMarkup.CONVEX
            and seen_title_1
            and heading is None
            and tag == "p"
            and _has_class(child, "title-gr-seq-level-1")
        ):
            txt = _normalize_inline(child.text_content())
            if txt:
                heading = txt
                continue

        if tag == "div" and _has_class(child, "grid-container") and _has_class(child, "grid-list"):
            lines = _render_grid_list_lines(child)
            if not lines:
                continue
            first_token = lines[0].split(" ", 1)[0]
            if re.fullmatch(r"\d+\.", first_token):
                _flush_unnumbered()
                paragraphs.append(ParsedParagraph(label=first_token[:-1], text="\n".join(lines)))
            elif re.fullmatch(r"[a-z]\)", first_token, re.IGNORECASE):
                _flush_unnumbered()
                paragraphs.append(
                    ParsedParagraph(label=first_token[:-1].lower(), text="\n".join(lines))
                )
            else:
                unnumbered_blocks.append(lines)
            continue

        lines = _render_block_lines(child)
        if lines:
            unnumbered_blocks.append(lines)

    _flush_unnumbered()
    return heading, paragraphs


def _parse_annex(
    anx_div: etree._Element,
    doc: LegalDocument,
    fecha_vigencia: date,
    markup: EurlexMarkup,
    source_order: int,
) -> ParsedUnit | SkippedUnit:
    """Construye un ``ParsedUnit`` de tipo ``UnitType.ANEXO``."""
    raw_id = _normalized_id(anx_div)
    suffix = raw_id[4:] if raw_id.startswith("anx_") else raw_id
    unit_id = f"anx-{_slugify_id_part(suffix)}"

    heading, paragraphs = _extract_annex_heading_and_body(anx_div, markup)
    if not paragraphs:
        return SkippedUnit(unit_id=unit_id, reason="Anexo vacío")

    return ParsedUnit(
        doc_id=doc.doc_id,
        norma=doc.norma,
        unit_type=UnitType.ANEXO,
        unit_id=unit_id,
        articulo=None,
        heading=heading,
        titulo=None,
        capitulo=None,
        seccion=None,
        paragraphs=paragraphs,
        fecha_vigencia=fecha_vigencia,
        source_order=source_order,
    )


def parse_eurlex(path: Path, doc: LegalDocument, fecha_vigencia: date) -> ParseResult:
    """Parsea un documento XHTML de EUR-Lex/Cellar en unidades estructurales ``ParsedUnit``.

    Detecta automáticamente el marcado (``oj-`` o ``CONVEX``) por su contenido, hereda la
    jerarquía Título/Capítulo/Sección desde el contexto léxico, excluye notas al pie y
    marcas de modificación consolidada, y garantiza salida determinista e idempotente.
    """
    if doc.source_format is not SourceFormat.EURLEX_HTML:
        raise EurlexParseError(
            f"El documento '{doc.doc_id}' tiene formato '{doc.source_format.value}', "
            "no 'eurlex_html'."
        )

    root = _load_html_root(path)
    markup = detect_eurlex_markup(root)
    _strip_noise_elements(root, markup)

    units: list[ParsedUnit] = []
    skipped: list[SkippedUnit] = []

    def _walk(
        node: etree._Element,
        hierarchy: tuple[str | None, str | None, str | None],
    ) -> None:
        titulo, capitulo, _seccion = hierarchy
        for child in node:
            if not isinstance(child.tag, str):
                continue
            if child.tag.lower() == "div":
                el_id = _normalized_id(child)
                if el_id.startswith("rct_"):
                    result = _parse_recital(child, doc, fecha_vigencia, len(units))
                    if isinstance(result, ParsedUnit):
                        units.append(result)
                    else:
                        skipped.append(result)
                    continue

                if el_id.startswith("art_") and _has_class(child, "eli-subdivision"):
                    result = _parse_article(
                        child, doc, fecha_vigencia, markup, hierarchy, len(units)
                    )
                    if isinstance(result, ParsedUnit):
                        units.append(result)
                    else:
                        skipped.append(result)
                    continue

                if el_id.startswith("anx_"):
                    result = _parse_annex(child, doc, fecha_vigencia, markup, len(units))
                    if isinstance(result, ParsedUnit):
                        units.append(result)
                    else:
                        skipped.append(result)
                    continue

                division = _extract_division_heading(child, markup)
                next_hierarchy = hierarchy
                if division is not None:
                    level, label = division
                    if level == "titulo":
                        next_hierarchy = (label, None, None)
                    elif level == "capitulo":
                        next_hierarchy = (titulo, label, None)
                    elif level == "seccion":
                        next_hierarchy = (titulo, capitulo, label)

                _walk(child, next_hierarchy)
                continue

            _walk(child, hierarchy)

    _walk(root, (None, None, None))

    if not units:
        raise EurlexParseError(
            f"No se extrajo ninguna unidad estructural de '{path}' (marcado '{markup.value}')."
        )

    return ParseResult(doc_id=doc.doc_id, units=units, skipped=skipped)
