"""Tests unitarios para ``finrag.contracts.retrieval``."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from finrag.contracts.retrieval import RetrievalMode

from .factories import make_chunk, make_retrieved, make_trace


def test_retrieved_chunk_requires_dense_or_sparse_score() -> None:
    """Exige al menos una puntuación densa o dispersa en ``RetrievedChunk``."""
    dense_only = make_retrieved(dense_score=0.7, sparse_score=None, sparse_rank=None)
    assert dense_only.dense_score == 0.7

    sparse_only = make_retrieved(dense_score=None, dense_rank=None, sparse_score=0.6)
    assert sparse_only.sparse_score == 0.6

    with pytest.raises(ValidationError):
        make_retrieved(dense_score=None, dense_rank=None, sparse_score=None, sparse_rank=None)


@pytest.mark.parametrize(
    "bad_score",
    [-0.01, 1.01],
    ids=["menor_que_cero", "mayor_que_uno"],
)
def test_retrieved_chunk_rejects_rerank_score_outside_unit_interval(bad_score: float) -> None:
    """Rechaza valores de ``rerank_score`` fuera de ``[0, 1]``."""
    with pytest.raises(ValidationError):
        make_retrieved(rerank_score=bad_score)


@pytest.mark.parametrize(
    "good_score",
    [0.0, 0.5, 1.0, None],
    ids=["minimo_0", "intermedio", "maximo_1", "nulo"],
)
def test_retrieved_chunk_accepts_valid_rerank_score(good_score: float | None) -> None:
    """Acepta valores de ``rerank_score`` dentro de ``[0, 1]`` o ``None``."""
    rc = make_retrieved(rerank_score=good_score)
    assert rc.rerank_score == good_score


@pytest.mark.parametrize(
    "good_id",
    ["C1", "C9", "C10", "C99"],
    ids=["un_digito_1", "un_digito_9", "dos_digitos_10", "dos_digitos_99"],
)
def test_retrieved_chunk_accepts_valid_citation_id(good_id: str) -> None:
    """Acepta ``citation_id`` con el formato ``C1``-``C99``."""
    rc = make_retrieved(citation_id=good_id)
    assert rc.citation_id == good_id


@pytest.mark.parametrize(
    "bad_id",
    ["X1", "C100", "C", "1", "c1"],
    ids=["prefijo_x", "tres_digitos", "sin_digito", "sin_prefijo", "minuscula"],
)
def test_retrieved_chunk_rejects_invalid_citation_id(bad_id: str) -> None:
    """Rechaza ``citation_id`` que no cumple el patrón ``^C\\d{1,2}$``."""
    with pytest.raises(ValidationError) as exc_info:
        make_retrieved(citation_id=bad_id)
    assert exc_info.value.errors()[0]["loc"] == ("citation_id",)


@pytest.mark.parametrize(
    "blank_query",
    ["", "   "],
    ids=["vacio", "solo_espacios"],
)
def test_trace_rejects_blank_query(blank_query: str) -> None:
    """Rechaza consultas vacías o compuestas únicamente por espacios en ``RetrievalTrace``."""
    with pytest.raises(ValidationError) as exc_info:
        make_trace(query=blank_query)
    assert exc_info.value.errors()[0]["loc"] == ("query",)


def test_trace_rejects_final_exceeding_top_k_final() -> None:
    """Rechaza una lista ``final`` con más fragmentos que ``top_k_final``."""
    chunks = [
        make_retrieved(citation_id="C1", final_rank=1),
        make_retrieved(
            citation_id="C2",
            final_rank=2,
            chunk=make_chunk(unit_id="art-20", articulo="20"),
        ),
    ]
    with pytest.raises(ValidationError):
        make_trace(top_k_final=1, final=chunks)


def test_trace_rejects_duplicate_citation_ids() -> None:
    """Rechaza identificadores ``citation_id`` duplicados en ``final``."""
    c1 = make_retrieved(citation_id="C1", final_rank=1)
    c1_dup = make_retrieved(citation_id="C1", final_rank=2)
    with pytest.raises(ValidationError):
        make_trace(final=[c1, c1_dup])


def test_hybrid_rerank_requires_tau_reranker_and_max_score() -> None:
    """Exige ``tau``, ``reranker_model`` y ``max_rerank_score`` en modo ``hybrid_rerank``."""
    with pytest.raises(ValidationError):
        make_trace(mode=RetrievalMode.HYBRID_RERANK, tau=None, gate_passed=False)

    with pytest.raises(ValidationError):
        make_trace(mode=RetrievalMode.HYBRID_RERANK, reranker_model=None)

    with pytest.raises(ValidationError):
        make_trace(mode=RetrievalMode.HYBRID_RERANK, max_rerank_score=None, gate_passed=False)


def test_hybrid_rerank_gate_passed_consistency_and_boundary() -> None:
    """Comprueba la coherencia de ``gate_passed`` frente a ``max_rerank_score >= tau``."""
    # Puntuación estrictamente inferior a tau: gate_passed=False pasa, True falla.
    below = make_trace(tau=0.6, max_rerank_score=0.59, gate_passed=False)
    assert below.gate_passed is False

    with pytest.raises(ValidationError):
        make_trace(tau=0.6, max_rerank_score=0.59, gate_passed=True)

    # Frontera exacta score == tau: gate_passed=True pasa, False falla.
    boundary = make_trace(tau=0.6, max_rerank_score=0.6, gate_passed=True)
    assert boundary.gate_passed is True

    with pytest.raises(ValidationError):
        make_trace(tau=0.6, max_rerank_score=0.6, gate_passed=False)

    # Puntuación superior a tau con gate_passed=False falla.
    with pytest.raises(ValidationError):
        make_trace(tau=0.6, max_rerank_score=0.85, gate_passed=False)

    # Lista final vacía sin max_rerank_score no puede superar el gate.
    empty_abstain = make_trace(final=[], tau=0.6, max_rerank_score=None, gate_passed=False)
    assert empty_abstain.gate_passed is False
    with pytest.raises(ValidationError):
        make_trace(final=[], tau=0.6, max_rerank_score=None, gate_passed=True)


@pytest.mark.parametrize(
    "mode",
    [RetrievalMode.DENSE, RetrievalMode.HYBRID],
    ids=["denso", "hibrido"],
)
def test_dense_and_hybrid_modes_do_not_require_tau(mode: RetrievalMode) -> None:
    """Comprueba que los modos ``dense`` y ``hybrid`` no requieren ``tau`` ni reranker."""
    trace = make_trace(mode=mode, tau=None, reranker_model=None, max_rerank_score=None)
    assert trace.tau is None
    assert trace.reranker_model is None
    assert "C1" in trace.by_citation_id()
