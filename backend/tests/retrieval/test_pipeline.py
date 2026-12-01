"""Tests del ``Retriever`` (etapa 2, gate τ, ``RetrievalTrace`` y CLI ``search``) — T2.7."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from finrag.contracts.legal import Norma, UnitType
from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace
from finrag.retrieval import RetrievalSettings, Retriever, build_index
from finrag.retrieval import __main__ as cli_main
from finrag.retrieval.embedder import EmbeddedText
from finrag.retrieval.search import HybridSearcher
from tests.contracts.factories import make_chunk
from tests.retrieval.fakes import FakeEmbedder, FakeReranker

ALIAS = "finrag_chunks"
_T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def _mini_corpus() -> list:
    return [
        make_chunk(
            norma=Norma.DORA,
            doc_id="32022R2554",
            unit_id="art-19",
            articulo="19",
            apartado="4",
            text="Notificación de incidentes graves relacionados con las TIC ante la autoridad.",
        ),
        make_chunk(
            norma=Norma.DORA,
            doc_id="32022R2554",
            unit_id="art-12",
            articulo="12",
            apartado=None,
            text="Políticas de copias de seguridad y procedimientos de restauración de sistemas.",
        ),
        make_chunk(
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="art-4",
            articulo="4",
            apartado=None,
            text="Alfabetización en materia de inteligencia artificial para el personal.",
        ),
        make_chunk(
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="art-5",
            articulo="5",
            apartado=None,
            text="Prácticas de inteligencia artificial prohibidas por riesgo inaceptable.",
        ),
        make_chunk(
            norma=Norma.MICA,
            doc_id="32023R1114",
            unit_id="art-70",
            articulo="70",
            apartado=None,
            text="Custodia de criptoactivos y fondos de clientes por los proveedores.",
        ),
        make_chunk(
            norma=Norma.AI_ACT,
            doc_id="32024R1689",
            unit_id="cons-1",
            unit_type=UnitType.CONSIDERANDO,
            articulo=None,
            apartado=None,
            sub_chunk_index=0,
            text="Considerando excluido.",
        ),
    ]


class _SpyEmbedder(FakeEmbedder):
    def __init__(self, dim: int = 16) -> None:
        super().__init__(dim=dim)
        self.query_calls = 0

    def encode_query(self, text: str) -> EmbeddedText:
        self.query_calls += 1
        return super().encode_query(text)


class _ControlledReranker:
    """Reranker falso que asigna puntuaciones según subcadenas contenidas en el pasaje."""

    model_name = "controlled-reranker"

    def __init__(self, scores_by_substring: dict[str, float], default: float = 0.1) -> None:
        self._scores = scores_by_substring
        self._default = default

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        out: list[float] = []
        for p in passages:
            score = self._default
            for substr, val in self._scores.items():
                if substr in p:
                    score = val
                    break
            out.append(score)
        return out


@pytest.fixture()
def indexed_env(tmp_path: Path) -> tuple[QdrantClient, _SpyEmbedder, RetrievalSettings]:
    chunks_path = tmp_path / "chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in _mini_corpus():
            f.write(json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False) + "\n")

    client = QdrantClient(":memory:")
    embedder = _SpyEmbedder(dim=16)
    build_index(
        client,
        chunks_path,
        embedder,
        alias=ALIAS,
        cache_dir=tmp_path / "cache",
        now=_T0,
    )
    settings = RetrievalSettings(
        qdrant_collection_alias=ALIAS,
        top_k_candidates=5,
        top_k_final=3,
        rrf_k=60,
        rerank_tau=None,
        _env_file=None,
    )
    return client, embedder, settings


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_tres_modos_devuelven_trace_valido(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
    mode: RetrievalMode,
) -> None:
    """Los tres modos devuelven un ``RetrievalTrace`` válido según el contrato."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)
    retriever = Retriever(searcher, FakeReranker(), settings)

    tau = 0.0 if mode is RetrievalMode.HYBRID_RERANK else None
    trace = retriever.retrieve("incidentes graves TIC", mode=mode, tau=tau)

    assert isinstance(trace, RetrievalTrace)
    assert trace.mode is mode
    assert len(trace.candidates) == 5
    assert len(trace.final) == 3
    assert trace.gate_passed is True
    if mode is RetrievalMode.HYBRID_RERANK:
        assert trace.reranker_model == "fake-reranker"
        assert trace.latencies.rerank_ms is not None
    else:
        assert trace.reranker_model is None
        assert trace.latencies.rerank_ms is None


def test_validacion_previa_sin_llamar_al_embedder(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
) -> None:
    """``hybrid_rerank`` sin τ o sin reranker, y consulta vacía → ``ValueError`` sin embeber."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)

    # Sin tau (ni en argumento ni en settings).
    retriever_sin_tau = Retriever(searcher, FakeReranker(), settings)
    with pytest.raises(ValueError, match="tau"):
        retriever_sin_tau.retrieve("incidentes", mode=RetrievalMode.HYBRID_RERANK)
    assert embedder.query_calls == 0

    # Sin reranker.
    retriever_sin_reranker = Retriever(searcher, None, settings)
    with pytest.raises(ValueError, match="reranker"):
        retriever_sin_reranker.retrieve("incidentes", mode=RetrievalMode.HYBRID_RERANK, tau=0.5)
    assert embedder.query_calls == 0

    # Consulta en blanco.
    with pytest.raises(ValueError, match="vacía"):
        retriever_sin_tau.retrieve("   ", mode=RetrievalMode.DENSE)
    assert embedder.query_calls == 0


def test_gate_en_el_limite_y_por_debajo(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
) -> None:
    """``max_rerank_score == tau`` pasa el gate (``True``); por debajo da ``False``."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)
    reranker = _ControlledReranker({"Custodia de criptoactivos": 0.65}, default=0.2)
    retriever = Retriever(searcher, reranker, settings)

    pasa = retriever.retrieve("incidentes", mode=RetrievalMode.HYBRID_RERANK, tau=0.65)
    assert pasa.max_rerank_score == pytest.approx(0.65)
    assert pasa.gate_passed is True

    no_pasa = retriever.retrieve("incidentes", mode=RetrievalMode.HYBRID_RERANK, tau=0.66)
    assert no_pasa.gate_passed is False


def test_rerank_promociona_candidato_y_mantiene_mapeo_citation_id(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
) -> None:
    """Un candidato con ``rrf_rank`` bajo y rerank alto sube a ``final``."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)

    # Descubrimos cuál es el último candidato en etapa 1 para darle la puntuación más alta.
    stage1 = searcher.search("incidentes graves TIC", QueryFilters(), RetrievalMode.HYBRID_RERANK)
    ultimo_id = stage1.hits[-1].chunk.unit_id
    ultimo_texto = stage1.hits[-1].chunk.text

    reranker = _ControlledReranker({ultimo_texto: 0.99}, default=0.2)
    retriever = Retriever(searcher, reranker, settings)
    trace = retriever.retrieve("incidentes graves TIC", mode=RetrievalMode.HYBRID_RERANK, tau=0.5)

    assert trace.final[0].chunk.unit_id == ultimo_id
    assert trace.final[0].citation_id == "C1"
    assert [c.citation_id for c in trace.final] == ["C1", "C2", "C3"]
    assert [c.final_rank for c in trace.final] == [1, 2, 3]

    # ``candidates`` está en orden de etapa 1 y comparte el mapeo ``chunk_id -> citation_id``.
    assert [c.chunk.chunk_id for c in trace.candidates] == [h.chunk.chunk_id for h in stage1.hits]
    mapa_candidates = {c.chunk.chunk_id: c.citation_id for c in trace.candidates}
    mapa_final = {c.chunk.chunk_id: c.citation_id for c in trace.final}
    for chunk_id, cid in mapa_final.items():
        assert mapa_candidates[chunk_id] == cid


def test_desempate_por_rrf_rank_y_chunk_id(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
) -> None:
    """Empates en ``rerank_score`` se resuelven por ``rrf_rank`` ascendente."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)
    stage1 = searcher.search("copias seguridad", QueryFilters(), RetrievalMode.HYBRID_RERANK)

    # Todos empatados a 0.5 → el orden final debe coincidir exactamente con rrf_rank.
    reranker = _ControlledReranker({}, default=0.5)
    retriever = Retriever(searcher, reranker, settings)
    trace = retriever.retrieve("copias seguridad", mode=RetrievalMode.HYBRID_RERANK, tau=0.4)

    assert [c.chunk.chunk_id for c in trace.final] == [
        h.chunk.chunk_id for h in stage1.hits[: settings.top_k_final]
    ]


def test_desempate_secundario_por_chunk_id_si_empata_rrf_rank(tmp_path: Path) -> None:
    """Si ``rerank_score`` y ``rrf_rank`` empatan (p. ej. mock), desempata por ``chunk_id``."""
    c_b = make_chunk(norma=Norma.DORA, unit_id="art-20", articulo="20", text="B")
    c_a = make_chunk(norma=Norma.DORA, unit_id="art-10", articulo="10", text="A")

    from finrag.retrieval.search import StageOneHit, StageOneResult

    class _TiedSearcher:
        embedding_model = "fake-embedder"

        def search(self, query, filters, mode):
            return StageOneResult(
                hits=[
                    StageOneHit(
                        chunk=c_b,
                        dense_score=0.5,
                        dense_rank=1,
                        sparse_score=None,
                        sparse_rank=None,
                        rrf_score=0.1,
                        rrf_rank=1,
                        stage1_rank=1,
                    ),
                    StageOneHit(
                        chunk=c_a,
                        dense_score=0.5,
                        dense_rank=1,
                        sparse_score=None,
                        sparse_rank=None,
                        rrf_score=0.1,
                        rrf_rank=1,
                        stage1_rank=2,
                    ),
                ],
                embed_ms=1.0,
                search_ms=1.0,
            )

    settings = RetrievalSettings(top_k_candidates=5, top_k_final=2, _env_file=None)
    reranker = _ControlledReranker({}, default=0.5)
    retriever = Retriever(_TiedSearcher(), reranker, settings)  # type: ignore[arg-type]

    trace = retriever.retrieve("algo", mode=RetrievalMode.HYBRID_RERANK, tau=0.4)
    assert [c.chunk.chunk_id for c in trace.final] == [c_a.chunk_id, c_b.chunk_id]


@pytest.mark.parametrize("mode", list(RetrievalMode))
def test_filtro_sin_resultados_en_tres_modos(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
    mode: RetrievalMode,
) -> None:
    """Filtro sin resultados devuelve ``[]``, ``gate_passed=False`` y ``rerank_ms=0.0``."""
    client, embedder, settings = indexed_env
    searcher = HybridSearcher(client, embedder, settings)
    retriever = Retriever(searcher, FakeReranker(), settings)

    tau = 0.5 if mode is RetrievalMode.HYBRID_RERANK else None
    trace = retriever.retrieve(
        "incidentes",
        filters=QueryFilters(normas=[Norma.BDE_CIRCULAR_5_2012]),
        mode=mode,
        tau=tau,
    )

    assert trace.candidates == []
    assert trace.final == []
    assert trace.gate_passed is False
    assert trace.max_rerank_score is None
    if mode is RetrievalMode.HYBRID_RERANK:
        assert trace.latencies.rerank_ms == 0.0
        assert trace.reranker_model == "fake-reranker"
    else:
        assert trace.latencies.rerank_ms is None
        assert trace.reranker_model is None


def test_cli_search_tabla_y_json(
    indexed_env: tuple[QdrantClient, _SpyEmbedder, RetrievalSettings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """La CLI ``search`` imprime tabla o JSON válido con filtros ``--norma`` repetibles."""
    client, embedder, settings = indexed_env
    monkeypatch.setattr(cli_main, "RetrievalSettings", lambda: settings)
    monkeypatch.setattr(cli_main, "_client", lambda _s: client)
    monkeypatch.setattr(cli_main, "BgeM3Embedder", lambda **_kw: embedder)
    monkeypatch.setattr(cli_main, "build_reranker", lambda *_a, **_kw: FakeReranker())

    cli_main.main(
        [
            "search",
            "incidentes graves",
            "--mode",
            "hybrid_rerank",
            "--tau",
            "0.1",
            "--norma",
            "DORA",
            "--norma",
            "AI_ACT",
            "--json",
        ]
    )
    salida_json = capsys.readouterr().out
    trace = RetrievalTrace.model_validate_json(salida_json)
    assert trace.mode is RetrievalMode.HYBRID_RERANK
    assert trace.filters.normas == [Norma.DORA, Norma.AI_ACT]

    cli_main.main(["search", "incidentes graves", "--mode", "hybrid"])
    salida_tabla = capsys.readouterr().out
    assert "Modo: hybrid" in salida_tabla
    assert "C1" in salida_tabla
