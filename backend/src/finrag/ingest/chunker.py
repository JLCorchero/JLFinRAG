"""Sub-chunker estructural y constructor de ``LegalChunk`` (T1.4).

Transforma cada ``ParsedUnit`` (artículo, Norma del BdE, considerando, anexo o disposición)
en uno o varios ``LegalChunk`` deterministas y listos para indexar.

Decisión de presupuesto de tokens (``max_tokens = 400`` y límite de 512 del reranker):
    El límite ``max_tokens`` se aplica al texto literal ``LegalChunk.text``, nunca a
    ``LegalChunk.embedding_text``. Al indexar se antepone ``LegalChunk.embedding_header``
    (idéntica para todos los sub-chunks de una misma unidad). Para garantizar que
    ``embedding_text`` quepa en los 512 tokens del reranker ``BAAI/bge-reranker-v2-m3``,
    ``chunk_unit`` calcula un presupuesto efectivo por unidad:

        ``effective_max = min(max_tokens, max(128, 512 - count(embedding_header) - 2))``

    Cuando una cabecera excepcionalmente larga deja menos de 128 tokens, se aplica el
    suelo de 128 y se registra un aviso en el log.

Jerarquía de cortes cuando un apartado supera el presupuesto efectivo:
    a) Frases (heurística conservadora que respeta abreviaturas jurídicas y decimales).
    b) Límites de elemento de lista (salto de línea + etiqueta ``1)``, ``a)``, ``i)``,
       ``—``, ``-``, ``•`` o ``;``/``:`` seguido de salto de línea).
    c) Enumeraciones en línea (``;`` seguido de espacio y minúscula).
    d) Ventana de palabras/tokens únicamente como último recurso.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from finrag.contracts.legal import LegalChunk, LegalDocument
from finrag.ingest.units import ParsedParagraph, ParsedUnit, ParseResult

if TYPE_CHECKING:
    from tokenizers import Tokenizer

logger = logging.getLogger(__name__)

DEFAULT_BGE_M3_REPO_ID = "BAAI/bge-m3"
DEFAULT_TOKENIZER_FILENAME = "tokenizer.json"
RERANKER_MAX_TOKENS = 512
HEADER_SEPARATOR_RESERVE = 2
MIN_TEXT_BUDGET = 128

_SENTENCE_END_CANDIDATE_RE = re.compile(r"([.!?…]+[\"'\u00bb)\]]*)(\s+)")
_LIST_BOUNDARY_RE = re.compile(
    r"(?<=[;:])[ \t]*\n+"
    r"|\n+[ \t]*(?=(?:"
    r"(?:\d+(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies))?"
    r"|[a-zA-Z]{1,3}"
    r"|[ivxlcdmIVXLCDM]+)\)\s"
    r"|[—\-\u2013•]\s"
    r"))"
)
_SEMICOLON_BOUNDARY_RE = re.compile(r"(?<=;)[ \t]+(?=[a-záéíóúüñ])")
_WORD_SPAN_RE = re.compile(r"\S+")
_LINE_PREFIX_RE = re.compile(
    r"\s*(?:"
    r"\d+(?:\.\d+)*(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies))?"
    r"|[ivxlcdm]+"
    r"|[a-z]"
    r")",
    re.IGNORECASE,
)
_DOTTED_NUMBER_RE = re.compile(r"\d+(?:\.\d+)+")
_ORPHAN_MAX_TOKENS = 30
_BRIEF_INTRO_MAX_TOKENS = 60
_EPIGRAPH_RE = re.compile(r"^(?:[A-ZÁÉÍÓÚÑ]\)\s+.{1,120}|\d+(?:\.\d+)*\.\s+[^.\n]{1,120})$")

# Abreviaturas jurídicas y generales habituales en español que no cierran frase.
_ABBREVIATIONS = frozenset(
    {
        "a",
        "anx",
        "ap",
        "apart",
        "apdo",
        "apdos",
        "art",
        "arts",
        "cap",
        "cf",
        "cfr",
        "cit",
        "col",
        "d",
        "dec",
        "dir",
        "disp",
        "dr",
        "dra",
        "ed",
        "ee",
        "ej",
        "etc",
        "excmo",
        "fig",
        "gr",
        "ilmo",
        "inc",
        "l",
        "n.º",
        "n.os",
        "nº",
        "num",
        "nums",
        "núm",
        "núms",
        "p",
        "pag",
        "pags",
        "parr",
        "pp",
        "pág",
        "págs",
        "pár",
        "párr",
        "rec",
        "ref",
        "reg",
        "s",
        "sec",
        "secc",
        "sig",
        "sigs",
        "sr",
        "sra",
        "sras",
        "sres",
        "ss",
        "tab",
        "tit",
        "tít",
        "uu",
        "v",
        "vid",
        "vol",
    }
)


class TokenCounter(Protocol):
    """Interfaz mínima para contar tokens sin acoplarse a una librería concreta."""

    def count(self, text: str) -> int:
        """Devuelve el número de tokens de ``text``."""
        ...


class BgeM3TokenCounter:
    """Contador de tokens basado exclusivamente en ``tokenizer.json`` de ``BAAI/bge-m3``."""

    def __init__(self, tokenizer: Tokenizer) -> None:
        self._tokenizer = tokenizer

    def count(self, text: str) -> int:
        """Cuenta los tokens de ``text`` sin añadir tokens especiales (``<s>``/``</s>``)."""
        if not text:
            return 0
        return len(self._tokenizer.encode(text, add_special_tokens=False).ids)


def load_bge_m3_counter() -> TokenCounter:
    """Descarga (o reutiliza caché local) solo ``tokenizer.json`` de ``BAAI/bge-m3``.

    No descarga ni carga pesos del modelo; coste 0 €.
    """
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    tokenizer_path = hf_hub_download(
        repo_id=DEFAULT_BGE_M3_REPO_ID,
        filename=DEFAULT_TOKENIZER_FILENAME,
    )
    return BgeM3TokenCounter(Tokenizer.from_file(tokenizer_path))


@dataclass(frozen=True)
class _ChunkDraft:
    """Borrador interno antes de calcular ``sub_chunk_total`` e ids del ``LegalChunk``."""

    text: str
    token_count: int
    apartado: str | None


def _unit_embedding_header(unit: ParsedUnit, doc: LegalDocument) -> str:
    """Obtiene ``LegalChunk.embedding_header`` de la unidad mediante un chunk provisional."""
    provisional_text = "x"
    provisional = LegalChunk(
        chunk_id=LegalChunk.make_chunk_id(doc.doc_id, unit.unit_id, 0),
        doc_id=doc.doc_id,
        norma=doc.norma,
        short_label=doc.short_label,
        unit_type=unit.unit_type,
        unit_id=unit.unit_id,
        article_id=f"{doc.norma.value}:{unit.unit_id}",
        titulo=unit.titulo,
        capitulo=unit.capitulo,
        seccion=unit.seccion,
        articulo=unit.articulo,
        apartado=None,
        heading=unit.heading,
        text=provisional_text,
        sub_chunk_index=0,
        sub_chunk_total=1,
        token_count=1,
        content_hash=LegalChunk.hash_text(provisional_text),
        fecha_vigencia=unit.fecha_vigencia,
        url_oficial=doc.url_oficial,
        language=doc.language,
    )
    return provisional.embedding_header


def _effective_text_budget(
    unit: ParsedUnit,
    doc: LegalDocument,
    counter: TokenCounter,
    max_tokens: int,
) -> int:
    """Calcula el máximo de tokens para ``LegalChunk.text`` descontando ``embedding_header``."""
    header = _unit_embedding_header(unit, doc)
    header_tokens = counter.count(header)
    available_for_text = RERANKER_MAX_TOKENS - header_tokens - HEADER_SEPARATOR_RESERVE
    if available_for_text < MIN_TEXT_BUDGET:
        logger.warning(
            "La cabecera jerárquica de '%s' (%s) ocupa %d tokens; deja %d (< %d) para el texto "
            "respecto al límite de %d del reranker. Se aplica el mínimo de %d tokens.",
            unit.unit_id,
            doc.norma.value,
            header_tokens,
            available_for_text,
            MIN_TEXT_BUDGET,
            RERANKER_MAX_TOKENS,
            MIN_TEXT_BUDGET,
        )
        available_for_text = MIN_TEXT_BUDGET
    return min(max_tokens, available_for_text)


def _format_apartado_range(paragraphs: list[ParsedParagraph]) -> str | None:
    """Calcula la etiqueta ``apartado`` para un grupo de párrafos consecutivos."""
    labels = [p.label for p in paragraphs if p.label is not None]
    if not labels:
        return None
    if len(labels) == 1 or labels[0] == labels[-1]:
        return labels[0]
    return f"{labels[0]}-{labels[-1]}"


def _append_trimmed_span(
    spans: list[tuple[int, int]],
    text: str,
    start: int,
    end: int,
) -> None:
    """Añade el span ``(start, end)`` recortando espacios externos si contiene texto."""
    segment = text[start:end]
    if not segment.strip():
        return
    left_trim = len(segment) - len(segment.lstrip())
    right_trim = len(segment) - len(segment.rstrip())
    spans.append((start + left_trim, end - right_trim))


def _is_sentence_boundary(
    text: str,
    punct_start: int,
    punct_and_close: str,
    ws: str,
    next_pos: int,
) -> bool:
    """Heurística conservadora para decidir si una puntuación seguida de espacio cierra frase."""
    if next_pos >= len(text):
        return False
    next_char = text[next_pos]

    if punct_and_close[0] in ("!", "?", "…") or punct_and_close.startswith("..."):
        return "\n" in ws or next_char.isupper() or next_char in "«\"'(¿¡[" or next_char.isdigit()

    # Numeración de apartado o lista al inicio de línea (p. ej. "1. Las entidades...").
    line_start = text.rfind("\n", 0, punct_start) + 1
    line_prefix = text[line_start:punct_start]
    if _LINE_PREFIX_RE.fullmatch(line_prefix):
        return False

    token_start = punct_start
    while token_start > 0 and not text[token_start - 1].isspace():
        token_start -= 1
    raw_token = text[token_start:punct_start]
    bare = raw_token.strip("\"'«¿¡([»)]").lower()

    if bare in _ABBREVIATIONS:
        return False
    if len(bare) == 1 and bare.isalpha():
        return False
    if (
        "." in bare
        and any(ch.isalpha() for ch in bare)
        and not _DOTTED_NUMBER_RE.fullmatch(bare)
        and not raw_token.endswith(")")
    ):
        return False

    if "\n" in ws:
        return True
    if next_char.islower():
        return False
    return next_char.isupper() or next_char in "«\"'¿¡([" or next_char.isdigit()


def _split_sentence_spans(text: str) -> list[tuple[int, int]]:
    """Divide ``text`` en spans ``(inicio, fin)`` de frases sin perder ni alterar caracteres."""
    spans: list[tuple[int, int]] = []
    start = 0

    for match in _SENTENCE_END_CANDIDATE_RE.finditer(text):
        punct_start = match.start(1)
        punct_and_close = match.group(1)
        ws = match.group(2)
        split_pos = match.end(1)
        next_pos = match.end(2)

        if not _is_sentence_boundary(text, punct_start, punct_and_close, ws, next_pos):
            continue

        _append_trimmed_span(spans, text, start, split_pos)
        start = next_pos

    _append_trimmed_span(spans, text, start, len(text))
    return spans


def _split_spans_by_regex(text: str, boundary_re: re.Pattern[str]) -> list[tuple[int, int]]:
    """Divide ``text`` en spans ``(inicio, fin)`` usando las coincidencias de ``boundary_re``."""
    spans: list[tuple[int, int]] = []
    start = 0
    for match in boundary_re.finditer(text):
        _append_trimmed_span(spans, text, start, match.start())
        start = match.end()
    _append_trimmed_span(spans, text, start, len(text))
    return spans


def _split_list_item_spans(text: str) -> list[tuple[int, int]]:
    """Divide ``text`` por elementos de lista (etiquetas tras salto o ``;``/``:`` + salto)."""
    return _split_spans_by_regex(text, _LIST_BOUNDARY_RE)


def _split_semicolon_spans(text: str) -> list[tuple[int, int]]:
    """Divide enumeraciones en línea separadas por ``;`` seguido de espacio y minúscula."""
    return _split_spans_by_regex(text, _SEMICOLON_BOUNDARY_RE)


def _split_word_by_chars(word: str, counter: TokenCounter, max_tokens: int) -> list[str]:
    """Divide una palabra sin espacios en ventanas de caracteres de tamaño ``<= max_tokens``."""
    pieces: list[str] = []
    pos = 0
    while pos < len(word):
        lo = pos + 1
        hi = len(word)
        best = pos
        while lo <= hi:
            mid = (lo + hi) // 2
            if counter.count(word[pos:mid]) <= max_tokens:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if best == pos:
            raise ValueError(
                f"Un carácter individual ('{word[pos]}') supera max_tokens={max_tokens}."
            )
        pieces.append(word[pos:best])
        pos = best
    return pieces


def _split_by_token_window(text: str, counter: TokenCounter, max_tokens: int) -> list[str]:
    """Último recurso: divide un segmento en ventanas de palabras/tokens ``<= max_tokens``."""
    word_spans = [(m.start(), m.end()) for m in _WORD_SPAN_RE.finditer(text)]
    if not word_spans:
        return []

    pieces: list[str] = []
    idx = 0
    while idx < len(word_spans):
        first_word = text[word_spans[idx][0] : word_spans[idx][1]]
        if counter.count(first_word) > max_tokens:
            pieces.extend(_split_word_by_chars(first_word, counter, max_tokens))
            idx += 1
            continue

        lo = idx + 1
        hi = len(word_spans)
        best = idx + 1
        while lo <= hi:
            mid = (lo + hi) // 2
            candidate = text[word_spans[idx][0] : word_spans[mid - 1][1]]
            if counter.count(candidate) <= max_tokens:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1

        pieces.append(text[word_spans[idx][0] : word_spans[best - 1][1]])
        idx = best

    return pieces


def _pack_spans(
    text: str,
    spans: list[tuple[int, int]],
    counter: TokenCounter,
    max_tokens: int,
    fallback: Callable[[str], list[str]],
) -> list[str]:
    """Empaqueta spans consecutivos mientras quepan y delega cualquier span que exceda."""
    pieces: list[str] = []
    group_start_idx: int | None = None
    group_end_idx: int | None = None

    def _flush_group() -> None:
        nonlocal group_start_idx, group_end_idx
        if group_start_idx is None or group_end_idx is None:
            return
        pieces.append(text[spans[group_start_idx][0] : spans[group_end_idx][1]])
        group_start_idx = None
        group_end_idx = None

    for idx, (s_start, s_end) in enumerate(spans):
        segment = text[s_start:s_end]
        if group_start_idx is not None:
            candidate = text[spans[group_start_idx][0] : s_end]
            if counter.count(candidate) <= max_tokens:
                group_end_idx = idx
                continue
            _flush_group()

        if counter.count(segment) <= max_tokens:
            group_start_idx = idx
            group_end_idx = idx
        else:
            pieces.extend(fallback(segment))

    _flush_group()
    return pieces


def _split_text_hierarchically(
    text: str,
    counter: TokenCounter,
    max_tokens: int,
) -> list[str]:
    """Aplica la jerarquía de cortes: a) frases -> b) listas -> c) ';' -> d) ventana."""

    def _by_window(segment: str) -> list[str]:
        return _split_by_token_window(segment, counter, max_tokens)

    def _by_semicolon(segment: str) -> list[str]:
        spans = _split_semicolon_spans(segment)
        return _pack_spans(segment, spans, counter, max_tokens, _by_window)

    def _by_list_items(segment: str) -> list[str]:
        spans = _split_list_item_spans(segment)
        return _pack_spans(segment, spans, counter, max_tokens, _by_semicolon)

    sentence_spans = _split_sentence_spans(text)
    return _pack_spans(text, sentence_spans, counter, max_tokens, _by_list_items)


def _split_oversized_paragraph(
    paragraph: ParsedParagraph,
    counter: TokenCounter,
    max_tokens: int,
) -> list[_ChunkDraft]:
    """Trocea un apartado que supera ``max_tokens`` siguiendo la jerarquía de cortes."""
    return [
        _ChunkDraft(
            text=piece,
            token_count=counter.count(piece),
            apartado=paragraph.label,
        )
        for piece in _split_text_hierarchically(paragraph.text, counter, max_tokens)
    ]


def _is_epigraph_or_intro(text: str, token_count: int) -> bool:
    """Devuelve ``True`` si el texto es un epígrafe o introducción breve sin cuerpo."""
    stripped = text.strip()
    if not stripped or token_count >= _BRIEF_INTRO_MAX_TOKENS:
        return False
    return stripped.endswith(":") or _EPIGRAPH_RE.fullmatch(stripped) is not None


def _is_orphan_draft(draft: _ChunkDraft) -> bool:
    """Devuelve ``True`` si un borrador es demasiado breve o solo contiene un epígrafe/intro."""
    return draft.token_count < _ORPHAN_MAX_TOKENS or _is_epigraph_or_intro(
        draft.text, draft.token_count
    )


def _merge_apartados(first: str | None, second: str | None) -> str | None:
    """Combina dos etiquetas ``apartado`` consecutivas en un rango coherente."""
    if first is None:
        return second
    if second is None or first == second:
        return first
    start = first.split("-", 1)[0]
    end = second.split("-", 1)[-1]
    return start if start == end else f"{start}-{end}"


def _try_merge_drafts(
    left: _ChunkDraft,
    right: _ChunkDraft,
    counter: TokenCounter,
    max_tokens: int,
) -> _ChunkDraft | None:
    """Une dos borradores consecutivos si el resultado cabe en ``max_tokens``."""
    combined_text = f"{left.text}\n\n{right.text}"
    combined_tokens = counter.count(combined_text)
    if combined_tokens > max_tokens:
        return None
    return _ChunkDraft(
        text=combined_text,
        token_count=combined_tokens,
        apartado=_merge_apartados(left.apartado, right.apartado),
    )


def _merge_orphan_drafts(
    drafts: list[_ChunkDraft],
    counter: TokenCounter,
    max_tokens: int,
) -> list[_ChunkDraft]:
    """Evita emitir borradores huérfanos uniéndolos al siguiente o, si no cabe, al anterior."""
    result = list(drafts)
    idx = 0
    while idx < len(result) and len(result) > 1:
        if not _is_orphan_draft(result[idx]):
            idx += 1
            continue

        if idx + 1 < len(result):
            merged_next = _try_merge_drafts(result[idx], result[idx + 1], counter, max_tokens)
            if merged_next is not None:
                result[idx : idx + 2] = [merged_next]
                continue

        if idx > 0:
            merged_prev = _try_merge_drafts(result[idx - 1], result[idx], counter, max_tokens)
            if merged_prev is not None:
                result[idx - 1 : idx + 1] = [merged_prev]
                idx -= 1
                continue

        idx += 1
    return result


def _build_drafts(
    unit: ParsedUnit,
    counter: TokenCounter,
    max_tokens: int,
) -> list[_ChunkDraft]:
    """Genera la secuencia determinista de borradores de chunk para una ``ParsedUnit``."""
    full_text = unit.text
    full_tokens = counter.count(full_text)
    if full_tokens <= max_tokens:
        return [_ChunkDraft(text=full_text, token_count=full_tokens, apartado=None)]

    drafts: list[_ChunkDraft] = []
    current_group: list[ParsedParagraph] = []

    def _make_group_draft(group: list[ParsedParagraph]) -> _ChunkDraft:
        group_text = "\n\n".join(p.text for p in group)
        return _ChunkDraft(
            text=group_text,
            token_count=counter.count(group_text),
            apartado=_format_apartado_range(group),
        )

    def _flush_group(pending_next: list[_ChunkDraft] | None = None) -> list[_ChunkDraft]:
        if not current_group:
            return pending_next or []
        trailing_epigraphs: list[ParsedParagraph] = []
        while len(current_group) >= 2 and _is_epigraph_or_intro(
            current_group[-1].text, counter.count(current_group[-1].text)
        ):
            trailing_epigraphs.insert(0, current_group.pop())

        if trailing_epigraphs and pending_next:
            epigraph_draft = _make_group_draft(trailing_epigraphs)
            merged = _try_merge_drafts(epigraph_draft, pending_next[0], counter, max_tokens)
            if merged is not None:
                drafts.append(_make_group_draft(current_group))
                current_group.clear()
                return [merged, *pending_next[1:]]
            # Si no cabe en el siguiente chunk, se queda con el anterior.
            current_group.extend(trailing_epigraphs)
        elif trailing_epigraphs:
            current_group.extend(trailing_epigraphs)

        drafts.append(_make_group_draft(current_group))
        current_group.clear()
        return pending_next or []

    for paragraph in unit.paragraphs:
        p_tokens = counter.count(paragraph.text)
        if current_group:
            candidate_text = "\n\n".join([*(p.text for p in current_group), paragraph.text])
            if p_tokens <= max_tokens and counter.count(candidate_text) <= max_tokens:
                current_group.append(paragraph)
                continue

            if p_tokens <= max_tokens:
                trailing_epigraphs: list[ParsedParagraph] = []
                while len(current_group) >= 2 and _is_epigraph_or_intro(
                    current_group[-1].text, counter.count(current_group[-1].text)
                ):
                    trailing_epigraphs.insert(0, current_group.pop())

                if trailing_epigraphs:
                    carried_text = "\n\n".join(
                        [*(p.text for p in trailing_epigraphs), paragraph.text]
                    )
                    if counter.count(carried_text) <= max_tokens:
                        drafts.append(_make_group_draft(current_group))
                        current_group.clear()
                        current_group.extend([*trailing_epigraphs, paragraph])
                        continue
                    current_group.extend(trailing_epigraphs)

                _flush_group()
                current_group.append(paragraph)
                continue

            next_drafts = _flush_group(_split_oversized_paragraph(paragraph, counter, max_tokens))
            drafts.extend(next_drafts)
            continue

        if p_tokens <= max_tokens:
            current_group.append(paragraph)
        else:
            drafts.extend(_split_oversized_paragraph(paragraph, counter, max_tokens))

    _flush_group()
    return _merge_orphan_drafts(drafts, counter, max_tokens)


def chunk_unit(
    unit: ParsedUnit,
    doc: LegalDocument,
    counter: TokenCounter,
    max_tokens: int = 400,
) -> list[LegalChunk]:
    """Convierte una ``ParsedUnit`` en uno o varios ``LegalChunk`` sin mezclar unidades.

    El presupuesto efectivo de ``LegalChunk.text`` es
    ``min(max_tokens, max(128, 512 - count(embedding_header) - 2))``, de modo que
    ``embedding_text`` (cabecera jerárquica + texto) se mantenga dentro de los 512 tokens
    del reranker ``BAAI/bge-reranker-v2-m3``.
    """
    if max_tokens < 1:
        raise ValueError(f"max_tokens debe ser >= 1, recibido {max_tokens}.")
    if unit.doc_id != doc.doc_id:
        raise ValueError(
            f"La unidad '{unit.unit_id}' pertenece a '{unit.doc_id}', no a '{doc.doc_id}'."
        )
    if unit.norma is not doc.norma:
        raise ValueError(
            f"La unidad '{unit.unit_id}' tiene norma '{unit.norma.value}', no '{doc.norma.value}'."
        )

    effective_max_tokens = _effective_text_budget(unit, doc, counter, max_tokens)
    drafts = _build_drafts(unit, counter, effective_max_tokens)
    total = len(drafts)
    article_id = f"{doc.norma.value}:{unit.unit_id}"

    chunks: list[LegalChunk] = []
    for idx, draft in enumerate(drafts):
        chunks.append(
            LegalChunk(
                chunk_id=LegalChunk.make_chunk_id(doc.doc_id, unit.unit_id, idx),
                doc_id=doc.doc_id,
                norma=doc.norma,
                short_label=doc.short_label,
                unit_type=unit.unit_type,
                unit_id=unit.unit_id,
                article_id=article_id,
                titulo=unit.titulo,
                capitulo=unit.capitulo,
                seccion=unit.seccion,
                articulo=unit.articulo,
                apartado=draft.apartado,
                heading=unit.heading,
                text=draft.text,
                sub_chunk_index=idx,
                sub_chunk_total=total,
                token_count=draft.token_count,
                content_hash=LegalChunk.hash_text(draft.text),
                fecha_vigencia=unit.fecha_vigencia,
                url_oficial=doc.url_oficial,
                language=doc.language,
            )
        )
    return chunks


def chunk_document(
    result: ParseResult,
    doc: LegalDocument,
    counter: TokenCounter,
    max_tokens: int = 400,
) -> list[LegalChunk]:
    """Sub-chunkea todas las unidades de un ``ParseResult`` en orden de ``source_order``."""
    if result.doc_id != doc.doc_id:
        raise ValueError(f"El ParseResult pertenece a '{result.doc_id}', no a '{doc.doc_id}'.")

    ordered_units = sorted(result.units, key=lambda u: u.source_order)
    chunks: list[LegalChunk] = []
    for unit in ordered_units:
        chunks.extend(chunk_unit(unit, doc, counter, max_tokens=max_tokens))
    return chunks
