"""Utilidades de normalización léxica para el parser BOE XML consolidado.

Incluye:
- Conversión de ordinales en español (hasta centenas, con soporte para sufijos ``bis``,
  ``ter``, ``quater``, etc.) a número arábigo normalizado.
- Normalización de identificadores ``unit_id`` en formato *kebab-case* ASCII.
- Catálogo documentado de patrones para detectar bloques derogados o suprimidos.
"""

from __future__ import annotations

import re
import unicodedata

NBSP = "\u00a0"

_LATIN_SUFFIXES: tuple[str, ...] = (
    "bis",
    "ter",
    "quater",
    "quinquies",
    "sexies",
    "septies",
    "octies",
    "nonies",
    "decies",
)

_UNITS_ORDINALS: dict[str, int] = {
    "primer": 1,
    "primero": 1,
    "primera": 1,
    "segundo": 2,
    "segunda": 2,
    "tercer": 3,
    "tercero": 3,
    "tercera": 3,
    "cuarto": 4,
    "cuarta": 4,
    "quinto": 5,
    "quinta": 5,
    "sexto": 6,
    "sexta": 6,
    "septimo": 7,
    "septima": 7,
    "octavo": 8,
    "octava": 8,
    "noveno": 9,
    "novena": 9,
    "nono": 9,
    "nona": 9,
}

_TEENS_ORDINALS: dict[str, int] = {
    "decimo": 10,
    "decima": 10,
    "undecimo": 11,
    "undecima": 11,
    "decimoprimer": 11,
    "decimoprimero": 11,
    "decimoprimera": 11,
    "duodecimo": 12,
    "duodecima": 12,
    "decimosegundo": 12,
    "decimosegunda": 12,
    "decimotercer": 13,
    "decimotercero": 13,
    "decimotercera": 13,
    "decimocuarto": 14,
    "decimocuarta": 14,
    "decimoquinto": 15,
    "decimoquinta": 15,
    "decimosexto": 16,
    "decimosexta": 16,
    "decimoseptimo": 17,
    "decimoseptima": 17,
    "decimoctavo": 18,
    "decimoctava": 18,
    "decimonoveno": 19,
    "decimonovena": 19,
    "decimonono": 19,
    "decimonona": 19,
}

_TENS_ORDINALS: dict[str, int] = {
    "vigesimo": 20,
    "vigesima": 20,
    "trigesimo": 30,
    "trigesima": 30,
    "cuadragesimo": 40,
    "cuadragesima": 40,
    "quincuagesimo": 50,
    "quincuagesima": 50,
    "sexagesimo": 60,
    "sexagesima": 60,
    "septuagesimo": 70,
    "septuagesima": 70,
    "octogesimo": 80,
    "octogesima": 80,
    "nonagesimo": 90,
    "nonagesima": 90,
}

_HUNDREDS_ORDINALS: dict[str, int] = {
    "centesimo": 100,
    "centesima": 100,
    "ducentesimo": 200,
    "ducentesima": 200,
    "tricentesimo": 300,
    "tricentesima": 300,
    "cuadringentesimo": 400,
    "cuadringentesima": 400,
    "quingentesimo": 500,
    "quingentesima": 500,
    "sexcentesimo": 600,
    "sexcentesima": 600,
    "septingentesimo": 700,
    "septingentesima": 700,
    "octingentesimo": 800,
    "octingentesima": 800,
    "noningentesimo": 900,
    "noningentesima": 900,
}

_ORDINAL_TOKENS: dict[str, int] = {
    **_UNITS_ORDINALS,
    **_TEENS_ORDINALS,
    **_TENS_ORDINALS,
    **_HUNDREDS_ORDINALS,
}

# Prefijos válidos cuando aparecen concatenados en una sola palabra (p. ej. "vigesimotercera").
_COMPOUND_PREFIXES: tuple[tuple[str, int], ...] = tuple(
    sorted(
        {**_HUNDREDS_ORDINALS, **_TENS_ORDINALS, "decimo": 10, "decima": 10}.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)

_DIGITS_ORDINAL_RE = re.compile(r"^(\d+)(?:\s*[.ºª°]+)?$")
_SUFFIX_TAIL_RE = re.compile(
    rf"^(?P<base>.+?)\s+(?P<suffix>{'|'.join(_LATIN_SUFFIXES)})$",
    re.IGNORECASE,
)

# Patrones documentados de bloques derogados o suprimidos en textos consolidados del BOE.
# Solo se aplican cuando el cuerpo completo del bloque es exclusivamente una marca de
# derogación/supresión (nunca sobre una Disposición derogatoria sustantiva que deroga otra norma).
DEROGATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "marca_corta_derogada_suprimida_anulada",
        re.compile(
            r"^[\(\[]?\s*(?:derogad[oa]s?|suprimid[oa]s?|anulad[oa]s?|vac[ií][oa]s?)"
            r"(?:\s+por\b[^.;]+)?\s*[\)\]]?\.?$",
            re.IGNORECASE,
        ),
    ),
    (
        "marca_sin_contenido",
        re.compile(
            r"^[\(\[]?\s*(?:se\s+deja\s+|dejad[oa]\s+)?sin\s+contenido"
            r"(?:\s+por\b[^.;]+)?\s*[\)\]]?\.?$",
            re.IGNORECASE,
        ),
    ),
    (
        "formula_queda_derogada",
        re.compile(
            r"^[\(\[]?\s*queda\s+(?:derogad[oa]|suprimid[oa]|anulad[oa]|sin\s+contenido)"
            r"(?:\s+(?:est[ae]\s+(?:norma|art[ií]culo|disposici[oó]n|precepto)|"
            r"la\s+presente\s+(?:norma|disposici[oó]n)))?"
            r"(?:\s+por\b[^.;]+)?\s*[\)\]]?\.?$",
            re.IGNORECASE,
        ),
    ),
)


def strip_accents(text: str) -> str:
    """Elimina signos diacríticos conservando caracteres base ASCII."""
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_whitespace(text: str) -> str:
    """Colapsa espacios, saltos de línea, tabuladores y espacios no separables."""
    return " ".join(text.replace(NBSP, " ").split())


def slugify_kebab(text: str) -> str:
    """Convierte un texto en identificador ASCII *kebab-case* válido para ``UnitId``."""
    # Eliminar marcadores ordinales antes de NFKD (NFKD descompone 'ª'/'º' en 'a'/'o').
    cleaned = re.sub(r"[ºª°.]", "", normalize_whitespace(text))
    ascii_text = strip_accents(cleaned).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if not slug:
        raise ValueError(f"No se pudo generar un slug válido a partir de {text!r}.")
    return slug


def _parse_single_ordinal_word(word: str) -> int | None:
    if word in _ORDINAL_TOKENS:
        return _ORDINAL_TOKENS[word]

    # Descomposición de formas unidas: "decimotercera", "vigesimocuarta", "centesimoprimera"...
    remaining = word
    total = 0
    matched_any = False
    while remaining:
        if remaining in _ORDINAL_TOKENS:
            total += _ORDINAL_TOKENS[remaining]
            return total
        prefix_hit = next(
            ((pref, val) for pref, val in _COMPOUND_PREFIXES if remaining.startswith(pref)),
            None,
        )
        if prefix_hit is None:
            return None
        pref, val = prefix_hit
        total += val
        remaining = remaining[len(pref) :]
        matched_any = True
    return total if matched_any else None


def parse_spanish_ordinal(raw: str) -> int | None:
    """Convierte un ordinal en español (p. ej. ``'vigésima tercera'``) a entero positivo."""
    no_markers = re.sub(r"[.ºª°]+$", "", normalize_whitespace(raw)).strip()
    cleaned = strip_accents(no_markers).lower()
    if not cleaned:
        return None
    if cleaned.isdigit():
        value = int(cleaned)
        return value if value > 0 else None

    tokens = cleaned.split()
    total = 0
    for token in tokens:
        val = _parse_single_ordinal_word(token)
        if val is None:
            return None
        total += val
    return total if total > 0 else None


def normalize_norma_number(raw: str) -> str:
    """Normaliza la numeración de una Norma (``'primera'`` → ``'1'``, ``'5 bis'`` → ``'5 bis'``).

    Soporta numeración arábiga con o sin marca ordinal (``'5.ª'`` → ``'5'``), ordinales
    españoles simples y compuestos hasta centenas, y sufijos latinos (``bis``, ``ter``, ...).
    """
    cleaned = normalize_whitespace(raw)
    if not cleaned:
        raise ValueError("Numeración de Norma vacía.")

    suffix: str | None = None
    suffix_match = _SUFFIX_TAIL_RE.match(cleaned)
    if suffix_match:
        cleaned = suffix_match.group("base").strip()
        suffix = suffix_match.group("suffix").lower()

    digits_match = _DIGITS_ORDINAL_RE.match(cleaned)
    if digits_match:
        base = str(int(digits_match.group(1)))
    else:
        ordinal_val = parse_spanish_ordinal(cleaned)
        if ordinal_val is not None:
            base = str(ordinal_val)
        else:
            # Caso excepcional como "única"
            base_ascii = strip_accents(cleaned).lower()
            if base_ascii in {"unica", "unico"}:
                base = "1"
            else:
                raise ValueError(f"Numeración de Norma no reconocida: {raw!r}")

    return f"{base} {suffix}" if suffix else base


def match_derogation_marker(text: str, *, is_derogatory_disposition: bool = False) -> str | None:
    """Devuelve el texto normalizado si ``text`` es solo una marca de derogación/supresión.

    En disposiciones derogatorias activas (p. ej. ``"Queda derogada la Circular 8/1990..."``),
    la cláusula nombra a la norma derogada y no supone que la propia disposición esté derogada.
    """
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return None

    for name, pattern in DEROGATION_PATTERNS:
        if (
            is_derogatory_disposition
            and name == "formula_queda_derogada"
            and not re.match(
                r"^[\(\[]?\s*queda\s+(?:derogad[oa]|suprimid[oa]|anulad[oa]|sin\s+contenido)"
                r"(?:\s+(?:est[ae]\s+disposici[oó]n|la\s+presente\s+disposici[oó]n))?"
                r"(?:\s+por\b[^.;]+)?\s*[\)\]]?\.?$",
                cleaned,
                re.IGNORECASE,
            )
        ):
            # Solo cuenta si explícitamente se autoderoga sin nombrar otra norma externa.
            continue
        if pattern.fullmatch(cleaned):
            return cleaned
    return None
