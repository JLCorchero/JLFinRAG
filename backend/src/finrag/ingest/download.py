"""Descarga reproducible del corpus oficial de FinRAG (Cellar UE XHTML y BOE XML).

Uso como módulo (la CLI unificada se completa en T1.7)::

    uv run python -m finrag.ingest.download --update-lock
    uv run python -m finrag.ingest.download
    uv run python -m finrag.ingest.download --only 32024R1689 32022R2554
    uv run python -m finrag.ingest.download --force --update-lock
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import re
import sys
import time
from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx
from lxml import etree
from lxml import html as lxml_html
from pydantic import BaseModel, ConfigDict, Field

from finrag.contracts import LegalDocument, Norma, SourceFormat
from finrag.ingest.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogError,
    load_catalog,
    raw_document_path,
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RAW_DIR = REPO_ROOT / "data" / "raw"
DEFAULT_MANIFEST_PATH = DEFAULT_RAW_DIR / "manifest.json"
DEFAULT_LOCK_PATH = REPO_ROOT / "docs" / "corpus" / "manifest.lock.json"

USER_AGENT = "FinRAG-corpus/0.1 (+https://github.com/JLCorchero/JLFinRAG)"

CELLAR_SPARQL_URL = "https://publications.europa.eu/webapi/rdf/sparql"
CELLAR_CELEX_URL_TEMPLATE = "https://publications.europa.eu/resource/celex/{celex}"
BOE_CONSOLIDATED_URL_TEMPLATE = (
    "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{doc_id}"
)
BOE_DIARIO_URL_TEMPLATE = "https://www.boe.es/diario_boe/xml.php?id={doc_id}"

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_CELEX_CONSOLIDATED_CODE_RE = re.compile(r"^(0\d{4}[RLD]\d{4})-(\d{8})$", re.IGNORECASE)
_EU_NUMBER_RE = re.compile(r"\b(\d{4}/\d{1,5})\b")
_CIRCULAR_NUMBER_RE = re.compile(r"\bCircular\s+(\d+/\d{4})\b", re.IGNORECASE)
_YYYYMMDD_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")

_SPANISH_LEGAL_MARKERS = (
    "artículo",
    "reglamento",
    "circular",
    "disposición",
    "norma",
    "diario oficial de la unión europea",
    "boletín oficial del estado",
    "el presente",
    "banco de españa",
    "— es —",
)

_ANTIBOT_MARKERS = (
    "experimental features",
    "awswaf",
    "awswafcookiedomainlist",
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "verify you are human",
    "human verification",
    "checking your browser",
    "captcha-delivery",
)


class DownloadError(RuntimeError):
    """Error general durante la descarga o validación del corpus."""


class AntiBotBlockedError(DownloadError):
    """La fuente devolvió un reto anti-bot, CAPTCHA o página de bloqueo."""


class DocumentVerificationError(DownloadError):
    """El texto descargado no supera la verificación de identificadores o idioma."""


class LockVerificationError(DownloadError):
    """El hash SHA-256 o el conjunto de documentos no coincide con ``manifest.lock.json``."""


class VersionType(StrEnum):
    """Tipo de versión descargada del documento normativo."""

    CONSOLIDADO = "consolidado"
    ORIGINAL = "original"


class IdentifierVerification(BaseModel):
    """Resultado de comprobar número, tipo de acto, órgano emisor e idioma en el texto."""

    number_ok: bool
    act_type_ok: bool
    issuer_ok: bool
    language_ok: bool = True
    details: list[str] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Devuelve ``True`` si todas las comprobaciones han pasado."""
        return self.number_ok and self.act_type_ok and self.issuer_ok and self.language_ok


class ManifestEntry(BaseModel):
    """Entrada detallada de descarga en ``data/raw/manifest.json``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_id: str
    norma: Norma
    resolved_url: str
    tipo: VersionType
    version_date: date
    downloaded_at: datetime
    sha256: str
    size_bytes: int
    http_status: int
    file_path: str
    verification: IdentifierVerification
    warnings: list[str] = Field(default_factory=list)


class RawManifest(BaseModel):
    """Manifiesto completo de descarga local (``data/raw/manifest.json``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    generated_at: datetime
    documents: list[ManifestEntry]


class LockEntry(BaseModel):
    """Entrada congelada en ``docs/corpus/manifest.lock.json``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_id: str
    resolved_url: str
    tipo: VersionType
    version_date: date
    sha256: str


class ManifestLock(BaseModel):
    """Fichero lock versionado en Git para verificar integridad del corpus."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    documents: list[LockEntry]


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_text(text: str) -> str:
    return " ".join(text.split()).casefold()


def _parse_yyyymmdd(raw: str | None) -> date | None:
    if not raw:
        return None
    match = _YYYYMMDD_RE.fullmatch(raw.strip())
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def detect_anti_bot(
    content: bytes,
    status_code: int,
    url: str,
    headers: Mapping[str, str] | None = None,
) -> str | None:
    """Detecta retos anti-bot, CAPTCHAs, retos WAF o páginas de «experimental features».

    Devuelve una descripción del motivo si se detecta bloqueo, o ``None`` en caso contrario.
    """
    if headers is not None:
        waf_action = headers.get("x-amzn-waf-action") or headers.get("X-Amzn-Waf-Action")
        if waf_action:
            return (
                f"Reto AWS WAF detectado en '{url}' "
                f"(HTTP {status_code}, x-amzn-waf-action='{waf_action}')."
            )

    text_sample = content[:65536].decode("utf-8", errors="ignore").casefold()

    for marker in _ANTIBOT_MARKERS:
        if marker in text_sample:
            return (
                f"Bloqueo o reto anti-bot detectado en '{url}' "
                f"(HTTP {status_code}, marcador '{marker}')."
            )

    if status_code == 202 and (
        not content.strip() or ("<html" in text_sample and "celex" not in text_sample)
    ):
        return (
            f"Respuesta sospechosa HTTP 202 (posible reto JS/WAF) en '{url}' "
            "sin contenido normativo."
        )

    if status_code in (403, 429) and ("access denied" in text_sample or "blocked" in text_sample):
        return f"Acceso denegado (HTTP {status_code}) al solicitar '{url}'."

    return None


def _extract_root_and_text(content: bytes, source_format: SourceFormat) -> tuple[Any, str]:
    if not content.strip():
        raise DownloadError("El contenido descargado está vacío.")

    if source_format is SourceFormat.BOE_XML:
        try:
            root = etree.fromstring(content)
        except etree.XMLSyntaxError as exc:
            raise DownloadError(f"XML del BOE mal formado: {exc}") from exc
        return root, " ".join(t.strip() for t in root.itertext() if t and t.strip())

    if source_format is SourceFormat.EURLEX_HTML:
        try:
            tree = lxml_html.fromstring(content)
        except (etree.ParserError, etree.XMLSyntaxError, ValueError) as exc:
            raise DownloadError(f"HTML/XHTML de Cellar mal formado: {exc}") from exc
        return tree, " ".join(t.strip() for t in tree.itertext() if t and t.strip())

    return None, content.decode("utf-8", errors="replace")


def extract_text_for_verification(content: bytes, source_format: SourceFormat) -> str:
    """Extrae el texto legible de un documento HTML/XHTML de Cellar o XML del BOE."""
    _, extracted = _extract_root_and_text(content, source_format)
    return extracted


def verify_document_identifiers(doc: LegalDocument, content: bytes) -> IdentifierVerification:
    """Verifica número de norma, tipo de acto, órgano emisor e idioma español."""
    root, extracted = _extract_root_and_text(content, doc.source_format)
    normalized = _normalize_text(extracted)
    details: list[str] = []

    # 1. Número de la norma
    eu_match = _EU_NUMBER_RE.search(doc.title)
    circ_match = _CIRCULAR_NUMBER_RE.search(doc.title)
    if circ_match:
        circ_num = circ_match.group(1)
        number_pattern = re.compile(rf"\bcircular\s+{re.escape(circ_num)}\b", re.IGNORECASE)
        number_ok = number_pattern.search(normalized) is not None
        expected_number = f"Circular {circ_num}"
    elif eu_match:
        eu_num = eu_match.group(1)
        number_ok = eu_num.casefold() in normalized
        expected_number = eu_num
    else:
        number_ok = doc.doc_id.casefold() in normalized
        expected_number = doc.doc_id

    if not number_ok:
        details.append(f"No se encontró el número de norma esperado ('{expected_number}').")

    # 2. Tipo de acto
    title_lower = doc.title.casefold()
    if "reglamento delegado" in title_lower:
        expected_act = "Reglamento Delegado"
        act_type_ok = "reglamento delegado" in normalized
    elif "reglamento" in title_lower:
        expected_act = "Reglamento"
        act_type_ok = "reglamento" in normalized
    elif "circular" in title_lower:
        expected_act = "Circular"
        act_type_ok = "circular" in normalized
    else:
        expected_act = doc.unit_type.value
        act_type_ok = expected_act in normalized

    if not act_type_ok:
        details.append(f"No se encontró el tipo de acto esperado ('{expected_act}').")

    # 3. Órgano emisor
    issuer_lower = doc.issuer.casefold()
    if "parlamento" in issuer_lower and "consejo" in issuer_lower:
        issuer_ok = "parlamento europeo" in normalized and "consejo" in normalized
        expected_issuer = "Parlamento Europeo y Consejo"
    elif "comisión" in issuer_lower or "comision" in issuer_lower:
        issuer_ok = "comisión" in normalized or "comision" in normalized
        expected_issuer = "Comisión"
    elif "banco de españa" in issuer_lower:
        issuer_ok = "banco de españa" in normalized
        expected_issuer = "Banco de España"
    else:
        issuer_ok = issuer_lower in normalized
        expected_issuer = doc.issuer

    if not issuer_ok:
        details.append(f"No se encontró el órgano emisor esperado ('{expected_issuer}').")

    # 4. Idioma esperado (español)
    language_ok = True
    if doc.language == "es":
        if doc.source_format is SourceFormat.EURLEX_HTML and root is not None:
            lang_attrs = [
                str(attr).strip().casefold()
                for attr in root.xpath("@lang | @xml:lang")
                if str(attr).strip()
            ]
            if lang_attrs and not any(val.startswith("es") for val in lang_attrs):
                language_ok = False
        marker_hits = sum(1 for marker in _SPANISH_LEGAL_MARKERS if marker in normalized)
        if marker_hits < 2:
            language_ok = False
        if not language_ok:
            details.append("El texto descargado no está en español ('es').")

    return IdentifierVerification(
        number_ok=number_ok,
        act_type_ok=act_type_ok,
        issuer_ok=issuer_ok,
        language_ok=language_ok,
        details=details,
    )


def build_cellar_consolidated_sparql_query(doc_id: str) -> str:
    """Construye la consulta SPARQL CDM para localizar versiones consolidadas de ``doc_id``."""
    return (
        "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>\n"
        "SELECT DISTINCT ?cons_celex ?date WHERE {\n"
        f'  {{ ?base cdm:resource_legal_id_celex "{doc_id}"^^'
        "<http://www.w3.org/2001/XMLSchema#string> . }\n"
        "  UNION\n"
        f'  {{ ?base cdm:resource_legal_id_celex "{doc_id}" . }}\n'
        "  ?cons cdm:act_consolidated_consolidates_resource_legal ?base .\n"
        "  ?cons cdm:resource_legal_id_celex ?cons_celex .\n"
        "  OPTIONAL { ?cons cdm:work_date_document ?date . }\n"
        "}\n"
    )


def parse_cellar_sparql_consolidated(
    payload: Mapping[str, Any],
    doc_id: str,
    today: date | None = None,
) -> tuple[str, date] | None:
    """Selecciona de la respuesta JSON de SPARQL la versión consolidada más reciente no futura."""
    reference_date = today or date.today()
    expected_prefix = f"0{doc_id[1:]}-".upper()

    results = payload.get("results")
    if not isinstance(results, Mapping):
        return None
    bindings = results.get("bindings")
    if not isinstance(bindings, list):
        return None

    candidates: list[tuple[date, str]] = []
    for row in bindings:
        if not isinstance(row, Mapping):
            continue
        celex_obj = row.get("cons_celex")
        if not isinstance(celex_obj, Mapping):
            continue
        raw_celex = str(celex_obj.get("value", "")).strip().upper()
        if not raw_celex.startswith(expected_prefix):
            continue
        match = _CELEX_CONSOLIDATED_CODE_RE.fullmatch(raw_celex)
        if not match:
            continue

        date_obj = row.get("date")
        parsed_date: date | None = None
        if isinstance(date_obj, Mapping):
            parsed_date = _parse_iso_date(str(date_obj.get("value", "")))
        if parsed_date is None:
            parsed_date = _parse_yyyymmdd(match.group(2))
        if parsed_date is None or parsed_date > reference_date:
            continue

        candidates.append((parsed_date, raw_celex))

    if not candidates:
        return None

    best_date, best_celex = max(candidates, key=lambda item: (item[0], item[1]))
    return best_celex, best_date


def is_valid_boe_consolidated_response(xml_bytes: bytes, status_code: int) -> bool:
    """Comprueba si la respuesta del API consolidado del BOE contiene un texto válido."""
    if status_code != 200 or not xml_bytes.strip():
        return False

    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        return False

    if root.tag == "response":
        code_text = root.findtext("./status/code")
        if code_text is not None and code_text.strip() != "200":
            return False
        bloques = root.xpath(".//texto//bloque")
        if bloques:
            return True
        texto_nodes = root.xpath(".//texto")
        return any("".join(node.itertext()).strip() for node in texto_nodes)

    return bool(root.xpath(".//bloque"))


def extract_boe_consolidated_version_date(
    xml_bytes: bytes,
    fallback_date: date,
    today: date | None = None,
) -> date:
    """Extrae la fecha de la última versión vigente del XML consolidado del BOE."""
    reference_date = today or date.today()
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        return fallback_date

    vigencia_dates: list[date] = []
    publicacion_dates: list[date] = []

    for version in root.xpath(".//version"):
        vig = _parse_yyyymmdd(version.get("fecha_vigencia"))
        if vig is not None and vig <= reference_date:
            vigencia_dates.append(vig)
        pub = _parse_yyyymmdd(version.get("fecha_publicacion"))
        if pub is not None and pub <= reference_date:
            publicacion_dates.append(pub)

    if vigencia_dates:
        return max(vigencia_dates)
    if publicacion_dates:
        return max(publicacion_dates)

    for texto in root.xpath(".//texto"):
        act_date = _parse_yyyymmdd(texto.get("fecha_actualizacion"))
        if act_date is not None and act_date <= reference_date:
            return act_date

    return fallback_date


def extract_boe_diario_publication_date(xml_bytes: bytes, fallback_date: date) -> date:
    """Extrae la fecha de publicación del XML del diario oficial del BOE."""
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        return fallback_date

    raw = root.findtext(".//metadatos/fecha_publicacion")
    parsed = _parse_yyyymmdd(raw)
    return parsed if parsed is not None else fallback_date


def _fetch_with_retries(
    client: httpx.Client,
    url: str,
    *,
    params: Mapping[str, str] | None = None,
    headers: dict[str, str] | None = None,
    max_retries: int = 3,
    backoff_base: float = 1.0,
) -> httpx.Response:
    """Ejecuta una petición GET con reintentos y backoff exponencial ante fallos transitorios."""
    last_exc: Exception | None = None
    merged_headers = {"User-Agent": USER_AGENT, **(headers or {})}

    for attempt in range(max_retries + 1):
        try:
            response = client.get(url, params=params, headers=merged_headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < max_retries:
                delay = backoff_base * (2**attempt)
                if delay > 0:
                    time.sleep(delay)
                continue
            raise DownloadError(
                f"Error de red al descargar '{url}' tras {max_retries + 1} intentos: {exc}"
            ) from exc

        anti_bot_reason = detect_anti_bot(
            response.content, response.status_code, url, headers=response.headers
        )
        if anti_bot_reason is not None:
            raise AntiBotBlockedError(anti_bot_reason)

        if response.status_code in _RETRYABLE_STATUS_CODES and attempt < max_retries:
            delay = backoff_base * (2**attempt)
            if delay > 0:
                time.sleep(delay)
            continue

        return response

    raise DownloadError(f"No se pudo completar la petición a '{url}': {last_exc}")


def query_cellar_consolidated_version(
    client: httpx.Client,
    doc_id: str,
    *,
    max_retries: int,
    backoff_base: float,
    today: date | None,
) -> tuple[str, date] | None:
    """Consulta el endpoint SPARQL de Cellar y devuelve ``(celex_consolidado, fecha)``."""
    sparql_query = build_cellar_consolidated_sparql_query(doc_id)
    resp = _fetch_with_retries(
        client,
        CELLAR_SPARQL_URL,
        params={"query": sparql_query, "format": "application/sparql-results+json"},
        headers={"Accept": "application/sparql-results+json"},
        max_retries=max_retries,
        backoff_base=backoff_base,
    )
    if resp.status_code != 200:
        raise DownloadError(f"SPARQL de Cellar devolvió HTTP {resp.status_code} para '{doc_id}'.")
    try:
        payload = resp.json()
    except ValueError as exc:
        raise DownloadError(f"Respuesta SPARQL no JSON para '{doc_id}': {exc}") from exc
    if not isinstance(payload, Mapping):
        raise DownloadError(f"Estructura SPARQL inesperada para '{doc_id}'.")
    return parse_cellar_sparql_consolidated(payload, doc_id, today=today)


def _cellar_headers(language: str) -> dict[str, str]:
    return {
        "Accept": "application/xhtml+xml, text/html",
        "Accept-Language": language,
    }


def _resolve_and_fetch_eurlex(
    client: httpx.Client,
    doc: LegalDocument,
    *,
    max_retries: int,
    backoff_base: float,
    today: date | None,
) -> tuple[bytes, str, VersionType, date, int, list[str]]:
    """Resuelve y descarga textos UE directamente desde Cellar (SPARQL + XHTML en español)."""
    warnings: list[str] = []
    cellar_headers = _cellar_headers(doc.language)

    if doc.prefer_consolidated:
        try:
            selected = query_cellar_consolidated_version(
                client,
                doc.doc_id,
                max_retries=max_retries,
                backoff_base=backoff_base,
                today=today,
            )
            if selected is not None:
                celex_cons, version_date = selected
                cons_url = CELLAR_CELEX_URL_TEMPLATE.format(celex=celex_cons)
                cons_resp = _fetch_with_retries(
                    client,
                    cons_url,
                    headers=cellar_headers,
                    max_retries=max_retries,
                    backoff_base=backoff_base,
                )
                if cons_resp.status_code == 200 and cons_resp.content.strip():
                    try:
                        cons_ver = verify_document_identifiers(doc, cons_resp.content)
                    except DownloadError as exc:
                        cons_ver = None
                        msg = (
                            f"{doc.doc_id}: consolidado '{celex_cons}' inválido ({exc}); "
                            "fallback al original de Cellar."
                        )
                        logger.warning(msg)
                        warnings.append(msg)

                    if cons_ver is not None and cons_ver.ok:
                        return (
                            cons_resp.content,
                            str(cons_resp.url),
                            VersionType.CONSOLIDADO,
                            version_date,
                            cons_resp.status_code,
                            warnings,
                        )
                    if cons_ver is not None:
                        msg = (
                            f"{doc.doc_id}: consolidado '{celex_cons}' no supera verificación ("
                            + "; ".join(cons_ver.details)
                            + "); fallback al original de Cellar."
                        )
                        logger.warning(msg)
                        warnings.append(msg)
                else:
                    msg = (
                        f"{doc.doc_id}: consolidado '{celex_cons}' sin XHTML disponible en Cellar "
                        f"(HTTP {cons_resp.status_code}); fallback al original de Cellar."
                    )
                    logger.warning(msg)
                    warnings.append(msg)
            else:
                msg = (
                    f"{doc.doc_id}: sin versión consolidada vigente en SPARQL de Cellar; "
                    "fallback al original de Cellar."
                )
                logger.warning(msg)
                warnings.append(msg)
        except AntiBotBlockedError:
            raise
        except DownloadError as exc:
            msg = (
                f"{doc.doc_id}: error al consultar consolidados en SPARQL de Cellar ({exc}); "
                "fallback al original de Cellar."
            )
            logger.warning(msg)
            warnings.append(msg)

    source_url = str(doc.source_url)
    resp = _fetch_with_retries(
        client,
        source_url,
        headers=cellar_headers,
        max_retries=max_retries,
        backoff_base=backoff_base,
    )
    if resp.status_code != 200:
        raise DownloadError(
            f"{doc.doc_id}: error HTTP {resp.status_code} al descargar '{source_url}'."
        )

    return (
        resp.content,
        str(resp.url),
        VersionType.ORIGINAL,
        doc.publication_date,
        resp.status_code,
        warnings,
    )


def _boe_headers_for_url(url: str) -> dict[str, str] | None:
    if "/datosabiertos/api/legislacion-consolidada/" in url:
        return {"Accept": "application/xml"}
    return None


def _has_boe_metadatos(xml_bytes: bytes) -> bool:
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        return False
    return root.find("./data/metadatos") is not None


def _resolve_and_fetch_boe(
    client: httpx.Client,
    doc: LegalDocument,
    *,
    max_retries: int,
    backoff_base: float,
    today: date | None,
) -> tuple[bytes, str, VersionType, date, int, list[str]]:
    warnings: list[str] = []
    source_url = str(doc.source_url)

    # Documentos cuyo source_url ya es /legislacion-consolidada/ (prefer_consolidated: false)
    if "/legislacion-consolidada/" in source_url:
        resp = _fetch_with_retries(
            client,
            source_url,
            headers={"Accept": "application/xml"},
            max_retries=max_retries,
            backoff_base=backoff_base,
        )
        if is_valid_boe_consolidated_response(resp.content, resp.status_code):
            content = resp.content
            resolved_url = str(resp.url)
            status_code = resp.status_code

            # El subrecurso /texto omite <metadatos>; si falta, consultamos /id/{doc_id}.
            stripped_url = source_url.rstrip("/")
            if not _has_boe_metadatos(content) and stripped_url.endswith("/texto"):
                parent_url = stripped_url[: -len("/texto")]
                try:
                    parent_resp = _fetch_with_retries(
                        client,
                        parent_url,
                        headers={"Accept": "application/xml"},
                        max_retries=max_retries,
                        backoff_base=backoff_base,
                    )
                    if is_valid_boe_consolidated_response(
                        parent_resp.content, parent_resp.status_code
                    ):
                        content = parent_resp.content
                        resolved_url = str(parent_resp.url)
                        status_code = parent_resp.status_code
                except DownloadError:
                    pass

            version_date = extract_boe_consolidated_version_date(
                content, doc.publication_date, today=today
            )
            return (
                content,
                resolved_url,
                VersionType.CONSOLIDADO,
                version_date,
                status_code,
                warnings,
            )

        msg = (
            f"{doc.doc_id}: la API de legislación consolidada del BOE no devolvió texto "
            f"en '{source_url}' (HTTP {resp.status_code}); fallback al XML del diario."
        )
        logger.warning(msg)
        warnings.append(msg)
        diario_url = BOE_DIARIO_URL_TEMPLATE.format(doc_id=doc.doc_id)
        diario_resp = _fetch_with_retries(
            client,
            diario_url,
            max_retries=max_retries,
            backoff_base=backoff_base,
        )
        if diario_resp.status_code != 200:
            raise DownloadError(
                f"{doc.doc_id}: error HTTP {diario_resp.status_code} al descargar '{diario_url}'."
            )
        pub_date = extract_boe_diario_publication_date(diario_resp.content, doc.publication_date)
        return (
            diario_resp.content,
            str(diario_resp.url),
            VersionType.ORIGINAL,
            pub_date,
            diario_resp.status_code,
            warnings,
        )

    # Si prefer_consolidated=True, intentar primero la API de legislación consolidada
    if doc.prefer_consolidated:
        cons_url = BOE_CONSOLIDATED_URL_TEMPLATE.format(doc_id=doc.doc_id)
        try:
            cons_resp = _fetch_with_retries(
                client,
                cons_url,
                headers={"Accept": "application/xml"},
                max_retries=max_retries,
                backoff_base=backoff_base,
            )
            if is_valid_boe_consolidated_response(cons_resp.content, cons_resp.status_code):
                version_date = extract_boe_consolidated_version_date(
                    cons_resp.content, doc.publication_date, today=today
                )
                return (
                    cons_resp.content,
                    str(cons_resp.url),
                    VersionType.CONSOLIDADO,
                    version_date,
                    cons_resp.status_code,
                    warnings,
                )
            msg = (
                f"{doc.doc_id}: sin versión consolidada en API BOE "
                f"(HTTP {cons_resp.status_code}); fallback al XML del diario."
            )
            logger.warning(msg)
            warnings.append(msg)
        except AntiBotBlockedError:
            raise
        except DownloadError as exc:
            msg = f"{doc.doc_id}: fallo al consultar API consolidada BOE ({exc}); fallback."
            logger.warning(msg)
            warnings.append(msg)

    resp = _fetch_with_retries(
        client,
        source_url,
        headers=_boe_headers_for_url(source_url),
        max_retries=max_retries,
        backoff_base=backoff_base,
    )
    if resp.status_code != 200:
        raise DownloadError(
            f"{doc.doc_id}: error HTTP {resp.status_code} al descargar '{source_url}'."
        )

    pub_date = extract_boe_diario_publication_date(resp.content, doc.publication_date)
    return (
        resp.content,
        str(resp.url),
        VersionType.ORIGINAL,
        pub_date,
        resp.status_code,
        warnings,
    )


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    tmp_path.replace(path)


def _atomic_write_text(path: Path, text: str) -> None:
    _atomic_write_bytes(path, text.encode("utf-8"))


def _load_existing_manifest(path: Path) -> dict[str, ManifestEntry]:
    if not path.exists():
        return {}
    try:
        manifest = RawManifest.model_validate_json(path.read_text(encoding="utf-8"))
        return {entry.doc_id: entry for entry in manifest.documents}
    except Exception:
        return {}


def _load_existing_lock(path: Path) -> ManifestLock | None:
    if not path.exists():
        return None
    return ManifestLock.model_validate_json(path.read_text(encoding="utf-8"))


def _build_lock_diff(old_lock: ManifestLock | None, new_lock: ManifestLock) -> str:
    if old_lock is None:
        lines = ["Lockfile creado por primera vez:"]
        for entry in new_lock.documents:
            lines.append(
                f"  + {entry.doc_id} [{entry.tipo.value} {entry.version_date}] "
                f"sha256={entry.sha256[:12]}..."
            )
        return "\n".join(lines)

    old_by_id = {e.doc_id: e for e in old_lock.documents}
    new_by_id = {e.doc_id: e for e in new_lock.documents}
    lines: list[str] = []

    for doc_id, new_entry in new_by_id.items():
        old_entry = old_by_id.get(doc_id)
        if old_entry is None:
            lines.append(
                f"  + {doc_id} [{new_entry.tipo.value} {new_entry.version_date}] "
                f"sha256={new_entry.sha256[:12]}..."
            )
        elif old_entry != new_entry:
            lines.append(
                f"  ~ {doc_id}: sha256 {old_entry.sha256[:12]} -> {new_entry.sha256[:12]}, "
                f"tipo {old_entry.tipo.value} -> {new_entry.tipo.value}, "
                f"fecha {old_entry.version_date} -> {new_entry.version_date}"
            )

    for doc_id in old_by_id:
        if doc_id not in new_by_id:
            lines.append(f"  - {doc_id} (eliminado)")

    if not lines:
        return "Sin cambios respecto al lockfile anterior."
    return "Cambios en manifest.lock.json:\n" + "\n".join(lines)


def verify_manifest_against_lock(
    manifest: RawManifest,
    lock_path: Path,
    *,
    partial: bool = False,
) -> None:
    """Comprueba que cada ``sha256`` del manifiesto coincide con ``manifest.lock.json``."""
    if not lock_path.exists():
        raise LockVerificationError(
            f"No existe el lockfile '{lock_path}'. Ejecuta con --update-lock para generarlo."
        )

    lock = ManifestLock.model_validate_json(lock_path.read_text(encoding="utf-8"))
    lock_by_id = {entry.doc_id: entry for entry in lock.documents}
    manifest_by_id = {entry.doc_id: entry for entry in manifest.documents}

    errors: list[str] = []
    for doc_id, m_entry in manifest_by_id.items():
        l_entry = lock_by_id.get(doc_id)
        if l_entry is None:
            errors.append(f"{doc_id}: presente en manifest pero ausente en el lockfile.")
        else:
            if l_entry.sha256 != m_entry.sha256:
                errors.append(
                    f"{doc_id}: sha256 distinto al lock "
                    f"(actual={m_entry.sha256[:12]}, lock={l_entry.sha256[:12]})."
                )
            if l_entry.tipo != m_entry.tipo:
                errors.append(
                    f"{doc_id}: tipo distinto al lock "
                    f"(actual={m_entry.tipo.value}, lock={l_entry.tipo.value})."
                )
            if l_entry.version_date != m_entry.version_date:
                errors.append(
                    f"{doc_id}: version_date distinta al lock "
                    f"(actual={m_entry.version_date}, lock={l_entry.version_date})."
                )

    if not partial:
        for doc_id in lock_by_id:
            if doc_id not in manifest_by_id:
                errors.append(f"{doc_id}: presente en el lockfile pero ausente en el manifest.")

    if errors:
        raise LockVerificationError(
            "Error de verificación contra manifest.lock.json:\n- " + "\n- ".join(errors)
        )


def download_document(
    doc: LegalDocument,
    *,
    raw_dir: Path = DEFAULT_RAW_DIR,
    client: httpx.Client | None = None,
    force: bool = False,
    max_retries: int = 3,
    backoff_base: float = 1.0,
    timeout: float = 30.0,
    today: date | None = None,
    existing_entry: ManifestEntry | None = None,
    lock_entry: LockEntry | None = None,
    allow_lock_mismatch: bool = False,
) -> tuple[ManifestEntry, bool]:
    """Descarga (o reutiliza si ya existe) un documento y verifica sus identificadores.

    Devuelve ``(ManifestEntry, fetched_over_http)``.
    """
    dest_path = raw_document_path(doc, raw_dir)

    if dest_path.exists() and not force:
        content = dest_path.read_bytes()
        verification = verify_document_identifiers(doc, content)
        if not verification.ok:
            raise DocumentVerificationError(
                f"{doc.doc_id}: el fichero local '{dest_path}' no supera la verificación: "
                + "; ".join(verification.details)
            )
        sha256 = _sha256_hex(content)
        if existing_entry is not None:
            resolved_url = existing_entry.resolved_url
            tipo = existing_entry.tipo
            version_date = existing_entry.version_date
            downloaded_at = existing_entry.downloaded_at
            http_status = existing_entry.http_status
            warnings = list(existing_entry.warnings)
        elif lock_entry is not None:
            if sha256 != lock_entry.sha256 and not allow_lock_mismatch:
                raise LockVerificationError(
                    f"{doc.doc_id}: falta su entrada en manifest.json y el sha256 del fichero "
                    f"local '{dest_path}' ({sha256[:12]}) no coincide con el lock "
                    f"({lock_entry.sha256[:12]}). Re-descarga con --force."
                )
            resolved_url = lock_entry.resolved_url
            tipo = lock_entry.tipo
            version_date = lock_entry.version_date
            downloaded_at = datetime.now(UTC)
            http_status = 200
            warnings = []
        else:
            resolved_url = str(doc.source_url)
            tipo = (
                VersionType.CONSOLIDADO
                if "/legislacion-consolidada/" in resolved_url
                else VersionType.ORIGINAL
            )
            version_date = doc.publication_date
            downloaded_at = datetime.now(UTC)
            http_status = 200
            warnings = []

        entry = ManifestEntry(
            doc_id=doc.doc_id,
            norma=doc.norma,
            resolved_url=resolved_url,
            tipo=tipo,
            version_date=version_date,
            downloaded_at=downloaded_at,
            sha256=sha256,
            size_bytes=len(content),
            http_status=http_status,
            file_path=str(dest_path),
            verification=verification,
            warnings=warnings,
        )
        return entry, False

    owns_client = client is None
    active_client = client or httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    )
    try:
        if doc.source_format is SourceFormat.EURLEX_HTML:
            content, resolved_url, tipo, version_date, http_status, warnings = (
                _resolve_and_fetch_eurlex(
                    active_client,
                    doc,
                    max_retries=max_retries,
                    backoff_base=backoff_base,
                    today=today,
                )
            )
        elif doc.source_format is SourceFormat.BOE_XML:
            content, resolved_url, tipo, version_date, http_status, warnings = (
                _resolve_and_fetch_boe(
                    active_client,
                    doc,
                    max_retries=max_retries,
                    backoff_base=backoff_base,
                    today=today,
                )
            )
        else:
            resp = _fetch_with_retries(
                active_client,
                str(doc.source_url),
                max_retries=max_retries,
                backoff_base=backoff_base,
            )
            if resp.status_code != 200:
                raise DownloadError(
                    f"{doc.doc_id}: error HTTP {resp.status_code} al descargar '{doc.source_url}'."
                )
            content = resp.content
            resolved_url = str(resp.url)
            tipo = VersionType.ORIGINAL
            version_date = doc.publication_date
            http_status = resp.status_code
            warnings = []
    finally:
        if owns_client:
            active_client.close()

    verification = verify_document_identifiers(doc, content)
    if not verification.ok:
        raise DocumentVerificationError(
            f"{doc.doc_id} ({resolved_url}): fallo en verificación de identificadores: "
            + "; ".join(verification.details)
        )

    _atomic_write_bytes(dest_path, content)
    entry = ManifestEntry(
        doc_id=doc.doc_id,
        norma=doc.norma,
        resolved_url=resolved_url,
        tipo=tipo,
        version_date=version_date,
        downloaded_at=datetime.now(UTC),
        sha256=_sha256_hex(content),
        size_bytes=len(content),
        http_status=http_status,
        file_path=str(dest_path),
        verification=verification,
        warnings=warnings,
    )
    return entry, True


def _filter_catalog_documents(
    documents: list[LegalDocument],
    *,
    only: Collection[str] | None,
    exclude: Collection[str] | None,
) -> list[LegalDocument]:
    known_ids = {d.doc_id for d in documents}
    if only is not None:
        only_set = set(only)
        unknown = sorted(only_set - known_ids)
        if unknown:
            raise CatalogError(f"Identificadores desconocidos en --only: {', '.join(unknown)}.")
        documents = [d for d in documents if d.doc_id in only_set]

    exclude_set = set(exclude) if exclude is not None else set()
    filtered: list[LegalDocument] = []
    for doc in documents:
        if doc.doc_id in exclude_set:
            logger.info("Omitiendo %s (excluido por configuración o --exclude).", doc.doc_id)
            continue
        filtered.append(doc)

    if not filtered:
        raise DownloadError("No queda ningún documento tras aplicar --only / --exclude.")
    return filtered


def download_corpus(
    *,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    raw_dir: Path = DEFAULT_RAW_DIR,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    lock_path: Path | None = DEFAULT_LOCK_PATH,
    force: bool = False,
    update_lock: bool = False,
    only: Collection[str] | None = None,
    exclude: Collection[str] | None = None,
    request_delay: float = 1.0,
    max_retries: int = 3,
    backoff_base: float = 1.0,
    timeout: float = 30.0,
    transport: httpx.BaseTransport | None = None,
    today: date | None = None,
) -> tuple[RawManifest, str | None]:
    """Descarga secuencialmente los documentos del catálogo, genera el manifiesto y verifica lock.

    Permite filtrar los documentos con ``only`` y ``exclude`` (por ``doc_id``).
    Devuelve ``(RawManifest, diff_del_lock_si_se_actualizó)``.
    """
    if lock_path is not None and not update_lock and not lock_path.exists():
        raise LockVerificationError(
            f"No existe el lockfile '{lock_path}'. Ejecuta con --update-lock para generarlo."
        )

    all_documents = load_catalog(catalog_path)
    documents = _filter_catalog_documents(all_documents, only=only, exclude=exclude)
    existing_manifest = _load_existing_manifest(manifest_path)
    existing_lock = _load_existing_lock(lock_path) if lock_path is not None else None
    lock_by_id = {e.doc_id: e for e in existing_lock.documents} if existing_lock else {}

    entries: list[ManifestEntry] = []
    errors: list[str] = []
    last_fetched_http = False

    client_kwargs: dict[str, Any] = {
        "headers": {"User-Agent": USER_AGENT},
        "timeout": timeout,
        "follow_redirects": True,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    with httpx.Client(**client_kwargs) as client:
        for idx, doc in enumerate(documents):
            if idx > 0 and last_fetched_http and request_delay > 0:
                time.sleep(request_delay)

            try:
                entry, fetched_http = download_document(
                    doc,
                    raw_dir=raw_dir,
                    client=client,
                    force=force,
                    max_retries=max_retries,
                    backoff_base=backoff_base,
                    timeout=timeout,
                    today=today,
                    existing_entry=existing_manifest.get(doc.doc_id),
                    lock_entry=lock_by_id.get(doc.doc_id),
                    allow_lock_mismatch=update_lock,
                )
                entries.append(entry)
                last_fetched_http = fetched_http
            except DownloadError as exc:
                logger.error("Error en %s: %s", doc.doc_id, exc)
                errors.append(f"{doc.doc_id}: {exc}")
                last_fetched_http = True

    manifest = RawManifest(generated_at=datetime.now(UTC), documents=entries)
    if entries:
        if only is not None and existing_manifest:
            merged_by_id = dict(existing_manifest)
            for entry in entries:
                merged_by_id[entry.doc_id] = entry
            ordered_ids = [d.doc_id for d in all_documents if d.doc_id in merged_by_id]
            full_manifest = RawManifest(
                generated_at=manifest.generated_at,
                documents=[merged_by_id[doc_id] for doc_id in ordered_ids],
            )
            _atomic_write_text(manifest_path, full_manifest.model_dump_json(indent=2) + "\n")
        else:
            _atomic_write_text(manifest_path, manifest.model_dump_json(indent=2) + "\n")

    if errors:
        raise DownloadError(
            "Se produjeron errores durante la descarga del corpus:\n- " + "\n- ".join(errors)
        )

    lock_diff: str | None = None
    if lock_path is not None:
        if update_lock:
            old_lock = _load_existing_lock(lock_path)
            new_lock_entries = [
                LockEntry(
                    doc_id=e.doc_id,
                    resolved_url=e.resolved_url,
                    tipo=e.tipo,
                    version_date=e.version_date,
                    sha256=e.sha256,
                )
                for e in entries
            ]
            if only is not None and old_lock is not None:
                merged_lock = {le.doc_id: le for le in old_lock.documents}
                for le in new_lock_entries:
                    merged_lock[le.doc_id] = le
                ordered_ids = [d.doc_id for d in all_documents if d.doc_id in merged_lock]
                new_lock = ManifestLock(documents=[merged_lock[i] for i in ordered_ids])
            else:
                new_lock = ManifestLock(documents=new_lock_entries)

            lock_diff = _build_lock_diff(old_lock, new_lock)
            _atomic_write_text(lock_path, new_lock.model_dump_json(indent=2) + "\n")
        else:
            verify_manifest_against_lock(manifest, lock_path, partial=bool(only) or bool(exclude))

    return manifest, lock_diff


def _split_id_list(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    items: list[str] = []
    for raw in values:
        for part in raw.split(","):
            cleaned = part.strip()
            if cleaned:
                items.append(cleaned)
    return items or None


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Descarga reproducible del corpus oficial de FinRAG."
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG_PATH,
        help="Ruta al catálogo YAML (por defecto docs/corpus/catalog.yaml).",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Directorio de descarga en bruto (por defecto data/raw).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Ruta a manifest.json (por defecto <raw-dir>/manifest.json).",
    )
    parser.add_argument(
        "--lock-file",
        type=Path,
        default=DEFAULT_LOCK_PATH,
        help="Ruta a manifest.lock.json (por defecto docs/corpus/manifest.lock.json).",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        default=None,
        help="Descarga únicamente los doc_id indicados (espacio o coma).",
    )
    parser.add_argument(
        "--exclude",
        nargs="+",
        default=None,
        help="Excluye los doc_id indicados (espacio o coma).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Fuerza la re-descarga aunque los ficheros locales ya existan.",
    )
    parser.add_argument(
        "--update-lock",
        action="store_true",
        help="Regenera docs/corpus/manifest.lock.json y muestra el diff.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada CLI temporal para T1.1."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _build_arg_parser().parse_args(argv)
    manifest_path = args.manifest if args.manifest is not None else args.raw_dir / "manifest.json"
    only_ids = _split_id_list(args.only)
    exclude_ids = _split_id_list(args.exclude)
    try:
        manifest, lock_diff = download_corpus(
            catalog_path=args.catalog,
            raw_dir=args.raw_dir,
            manifest_path=manifest_path,
            lock_path=args.lock_file,
            force=args.force,
            update_lock=args.update_lock,
            only=only_ids,
            exclude=exclude_ids,
        )
    except (DownloadError, CatalogError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for entry in manifest.documents:
        status_ver = (
            f"num={'OK' if entry.verification.number_ok else 'KO'},"
            f"acto={'OK' if entry.verification.act_type_ok else 'KO'},"
            f"emisor={'OK' if entry.verification.issuer_ok else 'KO'},"
            f"idioma={'OK' if entry.verification.language_ok else 'KO'}"
        )
        print(
            f"{entry.doc_id} | {entry.tipo.value} | {entry.version_date} | "
            f"{entry.size_bytes} B | {entry.sha256[:12]} | {status_ver} | {entry.resolved_url}"
        )
        for warning in entry.warnings:
            print(f"  AVISO: {warning}")

    if lock_diff is not None:
        print(lock_diff)
    else:
        print(f"Verificación contra '{args.lock_file}': OK ({len(manifest.documents)} documentos).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
