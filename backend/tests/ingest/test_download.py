"""Tests sin red para la descarga reproducible vía Cellar/BOE y lockfile (T1.1 / T1.1b)."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from finrag.contracts import LegalDocument, Norma, SourceFormat, UnitType
from finrag.ingest.catalog import CatalogError
from finrag.ingest.download import (
    USER_AGENT,
    AntiBotBlockedError,
    DocumentVerificationError,
    LockVerificationError,
    VersionType,
    download_corpus,
    download_document,
    main,
    parse_cellar_sparql_consolidated,
    verify_document_identifiers,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "download"


def _fixture_bytes(name: str) -> bytes:
    return (FIXTURES_DIR / name).read_bytes()


def _fixture_json(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def _sample_mica_doc(*, prefer_consolidated: bool = True) -> LegalDocument:
    return LegalDocument(
        norma=Norma.MICA,
        doc_id="32023R1114",
        short_label="MiCA",
        title="Reglamento (UE) 2023/1114 relativo a los mercados de criptoactivos",
        issuer="Parlamento Europeo y Consejo de la UE",
        publication_date=date(2023, 6, 9),
        fecha_aplicacion=date(2024, 12, 30),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa",
        source_url="https://publications.europa.eu/resource/celex/32023R1114",
        source_format=SourceFormat.EURLEX_HTML,
        unit_type=UnitType.ARTICULO,
        prefer_consolidated=prefer_consolidated,
    )


def _sample_dora_doc(*, prefer_consolidated: bool = True) -> LegalDocument:
    return LegalDocument(
        norma=Norma.DORA,
        doc_id="32022R2554",
        short_label="DORA",
        title=(
            "Reglamento (UE) 2022/2554 sobre la resiliencia operativa digital del sector financiero"
        ),
        issuer="Parlamento Europeo y Consejo de la UE",
        publication_date=date(2022, 12, 27),
        fecha_aplicacion=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
        source_url="https://publications.europa.eu/resource/celex/32022R2554",
        source_format=SourceFormat.EURLEX_HTML,
        unit_type=UnitType.ARTICULO,
        prefer_consolidated=prefer_consolidated,
    )


def _sample_rts_doc() -> LegalDocument:
    return LegalDocument(
        norma=Norma.DORA_RTS_ICT_RISK,
        doc_id="32024R1774",
        short_label="RTS DORA 2024/1774",
        title="Reglamento Delegado (UE) 2024/1774 — gestión del riesgo TIC",
        issuer="Comisión Europea",
        publication_date=date(2024, 6, 25),
        fecha_aplicacion=date(2024, 7, 15),
        url_oficial="https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj/spa",
        source_url="https://publications.europa.eu/resource/celex/32024R1774",
        source_format=SourceFormat.EURLEX_HTML,
        unit_type=UnitType.ARTICULO,
        prefer_consolidated=True,
    )


def _sample_boe_consolidated_doc() -> LegalDocument:
    return LegalDocument(
        norma=Norma.BDE_CIRCULAR_2_2016,
        doc_id="BOE-A-2016-1238",
        short_label="CBE 2/2016",
        title=(
            "Circular 2/2016, de 2 de febrero, del Banco de España, sobre supervisión y solvencia"
        ),
        issuer="Banco de España",
        publication_date=date(2016, 2, 9),
        fecha_aplicacion=date(2016, 2, 10),
        url_oficial="https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238",
        source_url="https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2016-1238",
        source_format=SourceFormat.BOE_XML,
        unit_type=UnitType.NORMA,
        prefer_consolidated=False,
    )


def _sample_boe_diario_doc() -> LegalDocument:
    return LegalDocument(
        norma=Norma.BDE_CIRCULAR_1_2026,
        doc_id="BOE-A-2026-22720",
        short_label="CBE 1/2026",
        title=(
            "Circular 1/2026, de 21 de octubre, del Banco de España, "
            "sobre la Central de Información de Riesgos"
        ),
        issuer="Banco de España",
        publication_date=date(2026, 10, 30),
        fecha_aplicacion=date(2026, 11, 19),
        url_oficial="https://www.boe.es/buscar/doc.php?id=BOE-A-2026-22720",
        source_url="https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-22720",
        source_format=SourceFormat.BOE_XML,
        unit_type=UnitType.NORMA,
        prefer_consolidated=True,
    )


def _write_mini_catalog(path: Path) -> None:
    path.write_text(
        """
documents:
  - norma: MICA
    doc_id: 32023R1114
    short_label: MiCA
    title: Reglamento (UE) 2023/1114 relativo a los mercados de criptoactivos
    issuer: Parlamento Europeo y Consejo de la UE
    publication_date: 2023-06-09
    fecha_aplicacion: 2024-12-30
    url_oficial: https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
    source_url: https://publications.europa.eu/resource/celex/32023R1114
    source_format: eurlex_html
    unit_type: articulo
    prefer_consolidated: true
  - norma: BDE_CIRCULAR_2_2016
    doc_id: BOE-A-2016-1238
    short_label: CBE 2/2016
    title: Circular 2/2016, de 2 de febrero, del Banco de España, sobre supervisión y solvencia
    issuer: Banco de España
    publication_date: 2016-02-09
    fecha_aplicacion: 2016-02-10
    url_oficial: https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
    source_url: https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2016-1238
    source_format: boe_xml
    unit_type: norma
    prefer_consolidated: false
  - norma: BDE_CIRCULAR_5_2012
    doc_id: BOE-A-2012-9058
    short_label: CBE 5/2012
    title: Circular 5/2012, de 27 de junio, del Banco de España, sobre transparencia
    issuer: Banco de España
    publication_date: 2012-07-06
    fecha_aplicacion: 2012-10-06
    url_oficial: https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058
    source_url: https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2012-9058
    source_format: boe_xml
    unit_type: norma
    prefer_consolidated: false
  - norma: BDE_CIRCULAR_1_2026
    doc_id: BOE-A-2026-22720
    short_label: CBE 1/2026
    title: Circular 1/2026, de 21 de octubre, del Banco de España, sobre la CIR
    issuer: Banco de España
    publication_date: 2026-10-30
    fecha_aplicacion: 2026-11-19
    url_oficial: https://www.boe.es/buscar/doc.php?id=BOE-A-2026-22720
    source_url: https://www.boe.es/diario_boe/xml.php?id=BOE-A-2026-22720
    source_format: boe_xml
    unit_type: norma
    prefer_consolidated: true
""".strip(),
        encoding="utf-8",
    )


def test_parse_cellar_sparql_consolidated() -> None:
    """Selecciona la versión consolidada del mismo acto más reciente y no futura."""
    selected = parse_cellar_sparql_consolidated(
        _fixture_json("cellar_sparql_with_consolidated.json"),
        "32023R1114",
        today=date(2026, 11, 30),
    )
    assert selected == ("02023R1114-20240109", date(2024, 1, 9))

    assert (
        parse_cellar_sparql_consolidated(
            _fixture_json("cellar_sparql_without_consolidated.json"),
            "32025R0305",
            today=date(2026, 11, 30),
        )
        is None
    )


def test_verify_document_identifiers_ok_ko_and_language() -> None:
    """Valida número, tipo de acto, órgano emisor e idioma español."""
    mica_cons_ok = verify_document_identifiers(
        _sample_mica_doc(), _fixture_bytes("cellar_mica_consolidated.xhtml")
    )
    assert mica_cons_ok.ok is True

    dora_ok = verify_document_identifiers(
        _sample_dora_doc(), _fixture_bytes("eurlex_dora_header.html")
    )
    assert dora_ok.ok is True

    rts_ok = verify_document_identifiers(
        _sample_rts_doc(), _fixture_bytes("eurlex_rts_1774_header.html")
    )
    assert rts_ok.ok is True

    boe_ok = verify_document_identifiers(
        _sample_boe_consolidated_doc(), _fixture_bytes("boe_consolidated_2_2016_header.xml")
    )
    assert boe_ok.ok is True

    wrong_ko = verify_document_identifiers(
        _sample_dora_doc(), _fixture_bytes("eurlex_wrong_doc_header.html")
    )
    assert wrong_ko.ok is False
    assert wrong_ko.number_ok is False
    assert wrong_ko.act_type_ok is False

    english_ko = verify_document_identifiers(
        _sample_dora_doc(), _fixture_bytes("cellar_dora_english.xhtml")
    )
    assert english_ko.ok is False
    assert english_ko.language_ok is False


def test_download_eu_via_cellar_sparql_consolidated(tmp_path: Path) -> None:
    """Usa Cellar como fuente principal (SPARQL + XHTML ES) sin tocar eur-lex.europa.eu."""
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["User-Agent"] == USER_AGENT
        url = str(request.url)
        assert "eur-lex.europa.eu" not in url
        requested_urls.append(url)
        if "webapi/rdf/sparql" in url:
            assert request.url.params.get("format") == "application/sparql-results+json"
            return httpx.Response(
                200, content=_fixture_bytes("cellar_sparql_with_consolidated.json")
            )
        if "resource/celex/02023R1114-20240109" in url:
            assert request.headers.get("Accept-Language") == "es"
            return httpx.Response(200, content=_fixture_bytes("cellar_mica_consolidated.xhtml"))
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        entry, fetched = download_document(
            _sample_mica_doc(),
            raw_dir=tmp_path,
            client=client,
            backoff_base=0.0,
            today=date(2026, 11, 30),
        )

    assert fetched is True
    assert len(requested_urls) == 2
    assert entry.tipo is VersionType.CONSOLIDADO
    assert entry.version_date == date(2024, 1, 9)
    assert entry.resolved_url.endswith("resource/celex/02023R1114-20240109")
    expected = _fixture_bytes("cellar_mica_consolidated.xhtml")
    assert entry.sha256 == hashlib.sha256(expected).hexdigest()
    assert (tmp_path / "32023R1114.html").read_bytes() == expected


def test_download_eu_fallbacks_to_cellar_original_with_warning(tmp_path: Path) -> None:
    """Si SPARQL no devuelve consolidado o el consolidado falla, usa original de Cellar."""

    def no_cons_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "webapi/rdf/sparql" in url:
            return httpx.Response(
                200, content=_fixture_bytes("cellar_sparql_without_consolidated.json")
            )
        if "resource/celex/32022R2554" in url:
            return httpx.Response(200, content=_fixture_bytes("eurlex_dora_header.html"))
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(no_cons_handler)) as client:
        entry, _ = download_document(
            _sample_dora_doc(),
            raw_dir=tmp_path,
            client=client,
            backoff_base=0.0,
            today=date(2026, 11, 30),
        )
    assert entry.tipo is VersionType.ORIGINAL
    assert entry.version_date == date(2022, 12, 27)
    assert any("sin versión consolidada vigente" in w for w in entry.warnings)

    # Si el consolidado en Cellar no está en español o da 404, cae al original con aviso
    def english_cons_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "webapi/rdf/sparql" in url:
            return httpx.Response(
                200, content=_fixture_bytes("cellar_sparql_with_consolidated.json")
            )
        if "resource/celex/02023R1114-20240109" in url:
            return httpx.Response(200, content=_fixture_bytes("cellar_dora_english.xhtml"))
        if "resource/celex/32023R1114" in url:
            return httpx.Response(200, content=_fixture_bytes("cellar_mica_consolidated.xhtml"))
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(english_cons_handler)) as client:
        entry2, _ = download_document(
            _sample_mica_doc(),
            raw_dir=tmp_path,
            client=client,
            force=True,
            backoff_base=0.0,
            today=date(2026, 11, 30),
        )
    assert entry2.tipo is VersionType.ORIGINAL
    assert any("no supera verificación" in w for w in entry2.warnings)


def test_download_boe_accept_header_and_fallback_to_diario(tmp_path: Path) -> None:
    """Verifica cabecera Accept: application/xml en API BOE, tipo consolidado y fallback."""
    seen_accept_headers: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_accept_headers.append((url, request.headers.get("Accept")))
        if "BOE-A-2016-1238" in url and "legislacion-consolidada" in url:
            return httpx.Response(200, content=_fixture_bytes("boe_consolidated_2_2016_header.xml"))
        if "BOE-A-2026-22720" in url and "legislacion-consolidada" in url:
            return httpx.Response(404, content=_fixture_bytes("boe_not_consolidated_404.xml"))
        if "diario_boe/xml.php?id=BOE-A-2026-22720" in url:
            return httpx.Response(200, content=_fixture_bytes("boe_diario_1_2026_header.xml"))
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        entry_2016, _ = download_document(
            _sample_boe_consolidated_doc(),
            raw_dir=tmp_path,
            client=client,
            backoff_base=0.0,
            today=date(2026, 11, 30),
        )
        entry_2026, _ = download_document(
            _sample_boe_diario_doc(),
            raw_dir=tmp_path,
            client=client,
            backoff_base=0.0,
            today=date(2026, 11, 30),
        )

    for url, accept in seen_accept_headers:
        if "/datosabiertos/api/legislacion-consolidada/" in url:
            assert accept == "application/xml"

    assert entry_2016.tipo is VersionType.CONSOLIDADO
    assert entry_2016.version_date == date(2022, 5, 11)

    assert entry_2026.tipo is VersionType.ORIGINAL
    assert entry_2026.version_date == date(2026, 10, 30)
    assert any("fallback" in w for w in entry_2026.warnings)


def test_download_retries_antibot_and_verification_failure(tmp_path: Path) -> None:
    """Prueba reintentos transitorios, detección de anti-bot y error de verificación."""
    attempts = 0

    def retry_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, text="Servicio temporalmente no disponible")
        return httpx.Response(200, content=_fixture_bytes("eurlex_dora_header.html"))

    with httpx.Client(transport=httpx.MockTransport(retry_handler)) as client:
        entry, _ = download_document(
            _sample_dora_doc(prefer_consolidated=False),
            raw_dir=tmp_path,
            client=client,
            max_retries=3,
            backoff_base=0.0,
        )
    assert attempts == 3
    assert entry.http_status == 200

    def antibot_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_fixture_bytes("eurlex_antibot_experimental.html"))

    with (
        httpx.Client(transport=httpx.MockTransport(antibot_handler)) as client,
        pytest.raises(AntiBotBlockedError, match="experimental features"),
    ):
        download_document(
            _sample_dora_doc(prefer_consolidated=False),
            raw_dir=tmp_path,
            client=client,
            force=True,
            backoff_base=0.0,
        )

    def wrong_doc_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_fixture_bytes("eurlex_wrong_doc_header.html"))

    with (
        httpx.Client(transport=httpx.MockTransport(wrong_doc_handler)) as client,
        pytest.raises(DocumentVerificationError, match="fallo en verificación"),
    ):
        download_document(
            _sample_dora_doc(prefer_consolidated=False),
            raw_dir=tmp_path,
            client=client,
            force=True,
            backoff_base=0.0,
        )


def test_download_corpus_skip_existing_lock_and_only_exclude(
    tmp_path: Path,
) -> None:
    """Valida skip sin --force, lockfile, diff, fallo por hash y --only/--exclude."""
    catalog_path = tmp_path / "catalog.yaml"
    _write_mini_catalog(catalog_path)
    raw_dir = tmp_path / "raw"
    manifest_path = raw_dir / "manifest.json"
    lock_path = tmp_path / "manifest.lock.json"

    xml_5_2012 = (
        _fixture_bytes("boe_consolidated_2_2016_header.xml")
        .decode("utf-8")
        .replace("Circular 2/2016", "Circular 5/2012")
        .replace("BOE-A-2016-1238", "BOE-A-2012-9058")
        .encode("utf-8")
    )

    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        url = str(request.url)
        if "webapi/rdf/sparql" in url:
            return httpx.Response(
                200, content=_fixture_bytes("cellar_sparql_with_consolidated.json")
            )
        if "resource/celex/02023R1114-20240109" in url:
            return httpx.Response(200, content=_fixture_bytes("cellar_mica_consolidated.xhtml"))
        if "BOE-A-2016-1238" in url:
            return httpx.Response(200, content=_fixture_bytes("boe_consolidated_2_2016_header.xml"))
        if "BOE-A-2012-9058" in url:
            return httpx.Response(200, content=xml_5_2012)
        if "BOE-A-2026-22720" in url and "legislacion-consolidada" in url:
            return httpx.Response(404, content=_fixture_bytes("boe_not_consolidated_404.xml"))
        if "diario_boe/xml.php?id=BOE-A-2026-22720" in url:
            return httpx.Response(200, content=_fixture_bytes("boe_diario_1_2026_header.xml"))
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)

    # Sin lock previo y sin update_lock falla antes de hacer peticiones
    with pytest.raises(LockVerificationError, match="No existe el lockfile"):
        download_corpus(
            catalog_path=catalog_path,
            raw_dir=raw_dir,
            manifest_path=manifest_path,
            lock_path=lock_path,
            update_lock=False,
            request_delay=0.0,
            backoff_base=0.0,
            transport=transport,
            today=date(2026, 11, 30),
        )
    assert call_count == 0

    # Con --update-lock procesa los 4 documentos del minicatálogo
    manifest1, diff1 = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=manifest_path,
        lock_path=lock_path,
        force=True,
        update_lock=True,
        request_delay=0.0,
        backoff_base=0.0,
        transport=transport,
        today=date(2026, 11, 30),
    )
    assert [e.doc_id for e in manifest1.documents] == [
        "32023R1114",
        "BOE-A-2016-1238",
        "BOE-A-2012-9058",
        "BOE-A-2026-22720",
    ]
    assert diff1 is not None and "Lockfile creado" in diff1
    first_calls = call_count
    assert first_calls == 6

    # Segunda ejecución sin --force ni --update-lock: 0 peticiones HTTP y lock OK
    manifest2, diff2 = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=manifest_path,
        lock_path=lock_path,
        force=False,
        update_lock=False,
        request_delay=0.0,
        backoff_base=0.0,
        transport=transport,
        today=date(2026, 11, 30),
    )
    assert call_count == first_calls
    assert diff2 is None
    assert [e.sha256 for e in manifest2.documents] == [e.sha256 for e in manifest1.documents]

    # --only y --exclude filtran correctamente y respetan el lockfile
    manifest_only, _ = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=manifest_path,
        lock_path=lock_path,
        force=False,
        update_lock=False,
        only=["32023R1114", "BOE-A-2016-1238"],
        exclude=["BOE-A-2016-1238"],
        request_delay=0.0,
        backoff_base=0.0,
        transport=transport,
        today=date(2026, 11, 30),
    )
    assert [e.doc_id for e in manifest_only.documents] == ["32023R1114"]

    manifest_excl, _ = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=manifest_path,
        lock_path=lock_path,
        force=False,
        update_lock=False,
        exclude=["BOE-A-2012-9058"],
        request_delay=0.0,
        backoff_base=0.0,
        transport=transport,
        today=date(2026, 11, 30),
    )
    assert [e.doc_id for e in manifest_excl.documents] == [
        "32023R1114",
        "BOE-A-2016-1238",
        "BOE-A-2026-22720",
    ]

    with pytest.raises(CatalogError, match="desconocidos en --only"):
        download_corpus(
            catalog_path=catalog_path,
            raw_dir=raw_dir,
            manifest_path=manifest_path,
            lock_path=lock_path,
            update_lock=True,
            only=["NO-EXISTE"],
            request_delay=0.0,
            backoff_base=0.0,
            transport=transport,
        )

    # Si se altera un fichero en disco, la verificación contra el lock falla
    mica_file = raw_dir / "32023R1114.html"
    mica_file.write_bytes(mica_file.read_bytes() + b"\n<!-- modificado -->\n")
    with pytest.raises(LockVerificationError, match="sha256 distinto al lock"):
        download_corpus(
            catalog_path=catalog_path,
            raw_dir=raw_dir,
            manifest_path=manifest_path,
            lock_path=lock_path,
            force=False,
            update_lock=False,
            request_delay=0.0,
            backoff_base=0.0,
            transport=transport,
            today=date(2026, 11, 30),
        )

    # Con --update-lock tras cambio muestra el diff legible
    _, diff3 = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=manifest_path,
        lock_path=lock_path,
        force=False,
        update_lock=True,
        request_delay=0.0,
        backoff_base=0.0,
        transport=transport,
        today=date(2026, 11, 30),
    )
    assert diff3 is not None and "~ 32023R1114" in diff3


def test_download_cli_error_exit_code(tmp_path: Path) -> None:
    """La CLI devuelve código distinto de cero cuando falla la descarga/lock."""
    exit_code = main(["--catalog", str(tmp_path / "missing.yaml")])
    assert exit_code == 1


def test_verify_manifest_against_lock_detecta_tipo_y_version_date_distintos(tmp_path: Path) -> None:
    """[P1-5] verify_manifest_against_lock compara también tipo y version_date."""
    from datetime import UTC, datetime

    from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, load_catalog
    from finrag.ingest.download import (
        IdentifierVerification,
        LockEntry,
        ManifestEntry,
        ManifestLock,
        RawManifest,
        verify_manifest_against_lock,
    )

    doc = load_catalog(DEFAULT_CATALOG_PATH)[0]
    entry = ManifestEntry(
        doc_id=doc.doc_id,
        norma=doc.norma,
        resolved_url="https://example.test/doc",
        tipo=VersionType.CONSOLIDADO,
        version_date=date(2026, 7, 27),
        downloaded_at=datetime(2026, 11, 30, tzinfo=UTC),
        sha256="abc123",
        size_bytes=10,
        http_status=200,
        file_path="data/raw/doc.html",
        verification=IdentifierVerification(
            number_ok=True, act_type_ok=True, issuer_ok=True, language_ok=True, details=[]
        ),
    )
    manifest = RawManifest(generated_at=datetime(2026, 11, 30, tzinfo=UTC), documents=[entry])
    lock_path = tmp_path / "manifest.lock.json"
    lock_path.write_text(
        ManifestLock(
            documents=[
                LockEntry(
                    doc_id=doc.doc_id,
                    resolved_url="https://example.test/doc",
                    tipo=VersionType.ORIGINAL,
                    version_date=date(2024, 6, 13),
                    sha256="abc123",
                )
            ]
        ).model_dump_json(),
        encoding="utf-8",
    )

    with pytest.raises(LockVerificationError) as exc_info:
        verify_manifest_against_lock(manifest, lock_path)
    msg = str(exc_info.value)
    assert "tipo distinto al lock" in msg
    assert "version_date distinta al lock" in msg


def test_raw_local_sin_manifest_recupera_del_lock_o_pide_force(tmp_path: Path) -> None:
    """[P1-5] Si falta manifest.json, recupera del lock si sha256 coincide o pide --force."""
    import yaml

    from finrag.ingest.catalog import DEFAULT_CATALOG_PATH, load_catalog
    from finrag.ingest.download import DownloadError, LockEntry, ManifestLock

    doc = load_catalog(DEFAULT_CATALOG_PATH)[0]
    catalog_path = tmp_path / "catalog.yaml"
    catalog_path.write_text(
        yaml.safe_dump({"documents": [doc.model_dump(mode="json")]}, sort_keys=False),
        encoding="utf-8",
    )
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw_file = raw_dir / f"{doc.doc_id}.html"
    content = (
        "<html><head><title>Reglamento (UE) 2024/1689 del Parlamento Europeo y del Consejo"
        "</title></head><body lang='es'><p>Reglamento (UE) 2024/1689 del Parlamento Europeo "
        "y del Consejo por el que se establecen normas armonizadas en materia de inteligencia "
        "artificial en la Unión Europea para las entidades y los sistemas.</p></body></html>"
    ).encode()
    raw_file.write_bytes(content)
    sha = hashlib.sha256(content).hexdigest()

    lock_path = tmp_path / "manifest.lock.json"
    lock_path.write_text(
        ManifestLock(
            documents=[
                LockEntry(
                    doc_id=doc.doc_id,
                    resolved_url="http://publications.europa.eu/resource/cellar/test-lock/DOC_1",
                    tipo=VersionType.CONSOLIDADO,
                    version_date=date(2026, 7, 27),
                    sha256=sha,
                )
            ]
        ).model_dump_json(),
        encoding="utf-8",
    )

    # Caso 1: sha256 coincide -> recupera resolved_url, tipo y version_date del lock sin red.
    manifest, _ = download_corpus(
        catalog_path=catalog_path,
        raw_dir=raw_dir,
        manifest_path=raw_dir / "manifest.json",
        lock_path=lock_path,
        force=False,
        update_lock=False,
        request_delay=0.0,
    )
    assert manifest.documents[0].resolved_url == (
        "http://publications.europa.eu/resource/cellar/test-lock/DOC_1"
    )
    assert manifest.documents[0].tipo is VersionType.CONSOLIDADO
    assert manifest.documents[0].version_date == date(2026, 7, 27)

    # Caso 2: falta manifest.json y sha256 no coincide -> error pidiendo --force.
    (raw_dir / "manifest.json").unlink()
    lock_path.write_text(
        ManifestLock(
            documents=[
                LockEntry(
                    doc_id=doc.doc_id,
                    resolved_url="http://publications.europa.eu/resource/cellar/test-lock/DOC_1",
                    tipo=VersionType.CONSOLIDADO,
                    version_date=date(2026, 7, 27),
                    sha256="0" * 64,
                )
            ]
        ).model_dump_json(),
        encoding="utf-8",
    )
    with pytest.raises(DownloadError, match="--force"):
        download_corpus(
            catalog_path=catalog_path,
            raw_dir=raw_dir,
            manifest_path=raw_dir / "manifest.json",
            lock_path=lock_path,
            force=False,
            update_lock=False,
            request_delay=0.0,
        )


def test_modelos_download_son_inmutables_y_prohiben_extras() -> None:
    """[P2-2] Los modelos de download.py usan frozen=True y extra='forbid'."""
    from pydantic import ValidationError

    from finrag.ingest.download import LockEntry, ManifestEntry, ManifestLock, RawManifest

    for cls in (ManifestEntry, RawManifest, LockEntry, ManifestLock):
        assert cls.model_config.get("frozen") is True
        assert cls.model_config.get("extra") == "forbid"

    with pytest.raises(ValidationError):
        LockEntry(
            doc_id="32024R1689",
            resolved_url="https://example.test",
            tipo=VersionType.ORIGINAL,
            version_date=date(2024, 6, 13),
            sha256="abc",
            campo_extra="prohibido",  # type: ignore[call-arg]
        )
