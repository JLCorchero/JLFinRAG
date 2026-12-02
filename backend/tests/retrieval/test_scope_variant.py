"""Tests SDD/TDD para la variante P1-10: ámbito del acto delegado en el texto indexado (T4.6)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

import pytest
import yaml
from qdrant_client import QdrantClient

from finrag.contracts.legal import LegalChunk, Norma, UnitType
from finrag.retrieval.__main__ import build_parser
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.embedder import EmbeddedText, Embedder
from finrag.retrieval.indexer import (
    _alias_collection,
    build_index,
    collection_prefix,
    is_scope_variant_collection,
)
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.scope import (
    DELEGATED_PARENT_REGULATIONS,
    format_embedding_text,
    load_catalog_titles,
)
from finrag.retrieval.search import HybridSearcher
from tests.retrieval.fakes import FakeEmbedder, FakeReranker


def _make_chunk(
    *,
    norma: Norma,
    doc_id: str,
    short_label: str,
    unit_id: str = "art-6",
    articulo: str = "6",
    unit_type: UnitType = UnitType.ARTICULO,
    heading: str = "Rúbrica de prueba",
    text: str = "Texto literal oficial de prueba sobre obligaciones regulatorias.",
) -> LegalChunk:
    return LegalChunk(
        chunk_id=LegalChunk.make_chunk_id(doc_id, unit_id, 0),
        doc_id=doc_id,
        norma=norma,
        short_label=short_label,
        unit_type=unit_type,
        unit_id=unit_id,
        article_id=f"{norma.value}:{unit_id}",
        articulo=articulo,
        heading=heading,
        text=text,
        sub_chunk_index=0,
        sub_chunk_total=1,
        token_count=12,
        content_hash=LegalChunk.hash_text(text),
        fecha_vigencia=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
    )


def _write_fake_catalog(path: Path) -> Path:
    docs = [
        {
            "norma": "AI_ACT",
            "title": "Reglamento (UE) 2024/1689 falso sobre IA",
        },
        {
            "norma": "DORA",
            "title": "Reglamento (UE) 2022/2554 falso sobre resiliencia operativa",
        },
        {
            "norma": "MICA",
            "title": "Reglamento (UE) 2023/1114 falso sobre criptoactivos",
        },
        {
            "norma": "DORA_RTS_ICT_RISK",
            "title": "RTS falso 2024/1774 sobre gestión del riesgo TIC",
        },
        {
            "norma": "DORA_RTS_INCIDENTS",
            "title": "RTS falso 2024/1772 sobre clasificación de incidentes TIC",
        },
        {
            "norma": "DORA_RTS_ICT_CONTRACTS",
            "title": "RTS falso 2024/1773 sobre acuerdos contractuales TIC",
        },
        {
            "norma": "MICA_RTS_CASP_AUTH",
            "title": "RTS falso 2025/305 sobre solicitud de autorización de CASP",
        },
        {
            "norma": "BDE_CIRCULAR_2_2016",
            "title": "Circular falsa 2/2016 sobre supervisión",
        },
    ]
    path.write_text(yaml.safe_dump({"documents": docs}, allow_unicode=True), encoding="utf-8")
    return path


def _sample_chunks() -> list[LegalChunk]:
    return [
        _make_chunk(
            norma=Norma.DORA,
            doc_id="32022R2554",
            short_label="DORA",
            unit_id="art-5",
            articulo="5",
            text="Marco de gobernanza y control interno para entidades financieras.",
        ),
        _make_chunk(
            norma=Norma.DORA_RTS_ICT_RISK,
            doc_id="32024R1774",
            short_label="RTS DORA 2024/1774",
            unit_id="art-1",
            articulo="1",
            text="Políticas y procedimientos de seguridad de las redes y sistemas.",
        ),
        _make_chunk(
            norma=Norma.DORA_RTS_INCIDENTS,
            doc_id="32024R1772",
            short_label="RTS DORA 2024/1772",
            unit_id="art-2",
            articulo="2",
            text="Umbrales de importancia para notificar incidentes graves.",
        ),
        _make_chunk(
            norma=Norma.DORA_RTS_ICT_CONTRACTS,
            doc_id="32024R1773",
            short_label="RTS DORA 2024/1773",
            unit_id="art-3",
            articulo="3",
            text="Cláusulas contractuales mínimas con proveedores TIC esenciales.",
        ),
        _make_chunk(
            norma=Norma.MICA_RTS_CASP_AUTH,
            doc_id="32025R0305",
            short_label="RTS MiCA 2025/305",
            unit_id="art-6",
            articulo="6",
            heading="Detección y prevención del blanqueo de capitales",
            text="Mecanismos de control interno y evaluación del riesgo.",
        ),
        _make_chunk(
            norma=Norma.BDE_CIRCULAR_2_2016,
            doc_id="BOE-A-2016-1238",
            short_label="CBE 2/2016",
            unit_type=UnitType.NORMA,
            unit_id="norma-8",
            articulo="8",
            text="Requisitos de recursos propios computables.",
        ),
    ]


class _SpyEmbedder(Embedder):
    """Envuelve FakeEmbedder registrando textos recibidos y conteo de llamadas."""

    model_name = "fake-embedder"
    precision: Literal["fp32", "fp16"] = "fp32"
    doc_max_length = 1024

    def __init__(self, dim: int = 16) -> None:
        self._inner = FakeEmbedder(dim=dim)
        self.dim = dim
        self.encoded_texts: list[str] = []

    def encode_documents(self, texts: Sequence[str]) -> list[EmbeddedText]:
        self.encoded_texts.extend(texts)
        return self._inner.encode_documents(texts)

    def encode_query(self, text: str) -> EmbeddedText:
        return self._inner.encode_query(text)


class _SpyReranker(FakeReranker):
    """Registra todos los pasajes recibidos por el reranker."""

    def __init__(self) -> None:
        self.seen_passages: list[str] = []

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        self.seen_passages.extend(passages)
        return super().score(query, passages)


def test_ca1_flag_index_scope_variant_por_defecto_y_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CA1: RetrievalSettings expone index_scope_variant=False y lee INDEX_SCOPE_VARIANT."""
    settings = RetrievalSettings(_env_file=None)
    assert hasattr(settings, "index_scope_variant")
    assert settings.index_scope_variant is False

    monkeypatch.setenv("INDEX_SCOPE_VARIANT", "true")
    settings_env = RetrievalSettings(_env_file=None)
    assert getattr(settings_env, "index_scope_variant", None) is True


def test_ca1_con_flag_desactivado_texto_identico_byte_a_byte(tmp_path: Path) -> None:
    """CA1: Con el flag desactivado, format_embedding_text devuelve chunk.embedding_text exacto."""
    catalog = _write_fake_catalog(tmp_path / "catalog.yaml")
    for chunk in _sample_chunks():
        out = format_embedding_text(chunk, scope_variant=False, catalog_path=catalog)
        assert out.encode("utf-8") == chunk.embedding_text.encode("utf-8")


def test_ca2_solo_actos_delegados_llevan_ambito_desde_catalogo(tmp_path: Path) -> None:
    """CA2: Solo los 4 RTS llevan línea de ámbito con título del catálogo y reglamento padre."""
    catalog = _write_fake_catalog(tmp_path / "catalog.yaml")
    titles = load_catalog_titles(catalog)

    assert set(DELEGATED_PARENT_REGULATIONS) == {
        Norma.DORA_RTS_ICT_RISK,
        Norma.DORA_RTS_INCIDENTS,
        Norma.DORA_RTS_ICT_CONTRACTS,
        Norma.MICA_RTS_CASP_AUTH,
    }

    for chunk in _sample_chunks():
        out = format_embedding_text(chunk, scope_variant=True, catalog_path=catalog)
        if chunk.norma in DELEGATED_PARENT_REGULATIONS:
            first_line, rest = out.split("\n", 1)
            assert titles[chunk.norma] in first_line
            if chunk.norma is Norma.MICA_RTS_CASP_AUTH:
                assert "Desarrolla el Reglamento (UE) 2023/1114 (MiCA)" in first_line
            else:
                assert "Desarrolla el Reglamento (UE) 2022/2554 (DORA)" in first_line
            assert rest == chunk.embedding_text
        else:
            assert out == chunk.embedding_text


def test_ca3_coherencia_entre_indexer_y_reranker(tmp_path: Path) -> None:
    """CA3: Indexer y Retriever pasan el mismo texto con ámbito al embedder y reranker."""
    catalog = _write_fake_catalog(tmp_path / "catalog.yaml")
    chunks = _sample_chunks()
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(
        "\n".join(json.dumps(c.model_dump(mode="json"), ensure_ascii=False) for c in chunks) + "\n",
        encoding="utf-8",
    )

    client = QdrantClient(":memory:")
    embedder = _SpyEmbedder()
    report = build_index(
        client,
        chunks_path,
        embedder,
        alias="finrag_chunks",
        cache_dir=tmp_path / "cache",
        scope_variant=True,
        catalog_path=catalog,
        now=datetime(2026, 12, 2, 10, 0, 0, tzinfo=UTC),
    )

    settings = RetrievalSettings(
        _env_file=None,
        qdrant_collection_alias=report.collection,
        index_scope_variant=True,
        rerank_tau=0.0,
        top_k_candidates=10,
        top_k_final=5,
    )
    reranker = _SpyReranker()
    retriever = Retriever(
        HybridSearcher(client, embedder, settings),
        reranker,
        settings,
        catalog_path=catalog,
    )
    retriever.retrieve("prevención del blanqueo en autorización de CASP")

    expected_rts = format_embedding_text(chunks[4], scope_variant=True, catalog_path=catalog)
    assert expected_rts in embedder.encoded_texts
    assert expected_rts in reranker.seen_passages
    assert chunks[4].embedding_text not in reranker.seen_passages


def test_ca4_coleccion_versionada_sin_mover_alias_y_cache_por_texto(tmp_path: Path) -> None:
    """CA4: Colección con sufijo de variante, alias intacto y caché reutiliza textos iguales."""
    catalog = _write_fake_catalog(tmp_path / "catalog.yaml")
    chunks = _sample_chunks()
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text(
        "\n".join(json.dumps(c.model_dump(mode="json"), ensure_ascii=False) for c in chunks) + "\n",
        encoding="utf-8",
    )

    client = QdrantClient(":memory:")
    cache_dir = tmp_path / "cache"

    # 1. Indexación base (mueve el alias)
    base_embedder = _SpyEmbedder()
    base_report = build_index(
        client,
        chunks_path,
        base_embedder,
        alias="finrag_chunks",
        cache_dir=cache_dir,
        now=datetime(2026, 12, 2, 9, 0, 0, tzinfo=UTC),
    )
    assert len(base_embedder.encoded_texts) == len(chunks)
    assert _alias_collection(client, "finrag_chunks") == base_report.collection

    # 2. Indexación variante: solo recalcula los 4 chunks RTS y NO mueve el alias
    var_embedder = _SpyEmbedder()
    var_report = build_index(
        client,
        chunks_path,
        var_embedder,
        alias="finrag_chunks",
        cache_dir=cache_dir,
        scope_variant=True,
        catalog_path=catalog,
        now=datetime(2026, 12, 2, 10, 0, 0, tzinfo=UTC),
    )
    assert var_report.collection != base_report.collection
    assert is_scope_variant_collection(var_report.collection) is True
    assert "_scope_" in var_report.collection
    assert _alias_collection(client, "finrag_chunks") == base_report.collection
    assert len(var_embedder.encoded_texts) == 4  # Solo los 4 RTS; DORA y BdE reutilizados

    # 3. Segunda indexación variante: 0 recalculos
    var_embedder_2 = _SpyEmbedder()
    build_index(
        client,
        chunks_path,
        var_embedder_2,
        alias="finrag_chunks",
        cache_dir=cache_dir,
        scope_variant=True,
        catalog_path=catalog,
        now=datetime(2026, 12, 2, 11, 0, 0, tzinfo=UTC),
    )
    assert len(var_embedder_2.encoded_texts) == 0


def test_ca4_cli_acepta_scope_variant() -> None:
    """CA4: La CLI `python -m finrag.retrieval index` acepta `--scope-variant`."""
    parser = build_parser()
    args = parser.parse_args(["index", "--scope-variant"])
    assert getattr(args, "scope_variant", False) is True


def test_ca5_legal_chunk_text_y_content_hash_intactos(tmp_path: Path) -> None:
    """CA5: El flag no altera LegalChunk.text, content_hash ni embedding_text del contrato."""
    catalog = _write_fake_catalog(tmp_path / "catalog.yaml")
    rts_chunk = _sample_chunks()[4]
    text_before = rts_chunk.text
    hash_before = rts_chunk.content_hash
    emb_before = rts_chunk.embedding_text

    formatted = format_embedding_text(rts_chunk, scope_variant=True, catalog_path=catalog)
    assert formatted != emb_before
    assert rts_chunk.text == text_before
    assert rts_chunk.content_hash == hash_before
    assert rts_chunk.embedding_text == emb_before


def test_ca7_comportamiento_por_defecto_intacto() -> None:
    """CA7: Sin --scope-variant, collection_prefix mantiene el formato exacto original."""
    assert collection_prefix("a" * 64, "BAAI/bge-m3", "123456") == (
        collection_prefix("a" * 64, "BAAI/bge-m3", "123456", scope_variant=False)
    )
