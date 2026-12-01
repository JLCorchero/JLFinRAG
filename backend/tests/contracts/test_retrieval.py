"""Tests unitarios para ``finrag.contracts.retrieval``."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from finrag.contracts.retrieval import QueryFilters, RetrievalMode, RetrievalTrace, StageLatencies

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
    ["C0", "C00", "C01", "X1", "C100", "C", "1", "c1", "C\uff11", "C1\uff11"],
    ids=[
        "cero",
        "doble_cero",
        "cero_izquierda",
        "prefijo_x",
        "tres_digitos",
        "sin_digito",
        "sin_prefijo",
        "minuscula",
        "unicode_ancho_completo_1",
        "unicode_ancho_completo_2",
    ],
)
def test_retrieved_chunk_rejects_invalid_citation_id(bad_id: str) -> None:
    """Rechaza ``citation_id`` fuera de ``^C[1-9][0-9]?$`` (incluyendo C0 y Unicode)."""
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
    below_chunk = make_retrieved(rerank_score=0.59)
    below = make_trace(final=[below_chunk], tau=0.6, max_rerank_score=0.59, gate_passed=False)
    assert below.gate_passed is False

    with pytest.raises(ValidationError):
        make_trace(final=[below_chunk], tau=0.6, max_rerank_score=0.59, gate_passed=True)

    # Frontera exacta score == tau: gate_passed=True pasa, False falla.
    boundary_chunk = make_retrieved(rerank_score=0.6)
    boundary = make_trace(final=[boundary_chunk], tau=0.6, max_rerank_score=0.6, gate_passed=True)
    assert boundary.gate_passed is True

    with pytest.raises(ValidationError):
        make_trace(final=[boundary_chunk], tau=0.6, max_rerank_score=0.6, gate_passed=False)

    # Puntuación superior a tau con gate_passed=False falla.
    above_chunk = make_retrieved(rerank_score=0.85)
    with pytest.raises(ValidationError):
        make_trace(final=[above_chunk], tau=0.6, max_rerank_score=0.85, gate_passed=False)

    # Lista final vacía sin max_rerank_score no puede superar el gate.
    empty_abstain = make_trace(final=[], tau=0.6, max_rerank_score=None, gate_passed=False)
    assert empty_abstain.gate_passed is False
    with pytest.raises(ValidationError):
        make_trace(final=[], tau=0.6, max_rerank_score=None, gate_passed=True)

    # Regresión P1-N1: final=[] con max_rerank_score distinto de None debe rechazarse.
    empty_valid = make_trace(
        final=[],
        candidates=[],
        tau=0.5,
        max_rerank_score=None,
        gate_passed=False,
    )
    assert empty_valid.max_rerank_score is None
    assert empty_valid.gate_passed is False

    with pytest.raises(ValidationError):
        make_trace(
            final=[],
            candidates=[],
            tau=0.5,
            max_rerank_score=0.99,
            gate_passed=True,
        )

    with pytest.raises(ValidationError):
        make_trace(
            final=[],
            candidates=[],
            tau=0.5,
            max_rerank_score=0.99,
            gate_passed=False,
        )


@pytest.mark.parametrize(
    "mode",
    [RetrievalMode.DENSE, RetrievalMode.HYBRID],
    ids=["denso", "hibrido"],
)
def test_dense_and_hybrid_modes_invariants(mode: RetrievalMode) -> None:
    """Comprueba restricciones de ``dense`` e ``hybrid`` sobre reranker, tau y ``gate_passed``."""
    trace = make_trace(mode=mode, tau=None, reranker_model=None, max_rerank_score=None)
    assert trace.tau is None
    assert trace.reranker_model is None
    assert trace.gate_passed is True
    assert "C1" in trace.by_citation_id()

    empty_trace = make_trace(mode=mode, final=[], gate_passed=False)
    assert empty_trace.gate_passed is False

    with pytest.raises(ValidationError):
        make_trace(mode=mode, final=[], gate_passed=True)
    with pytest.raises(ValidationError):
        make_trace(mode=mode, gate_passed=False)
    with pytest.raises(ValidationError):
        make_trace(mode=mode, tau=0.5)
    with pytest.raises(ValidationError):
        make_trace(mode=mode, reranker_model="BAAI/bge-reranker-v2-m3")
    with pytest.raises(ValidationError):
        make_trace(mode=mode, max_rerank_score=0.9)


def test_trace_rejects_top_k_candidates_and_chunk_id_invariants() -> None:
    """Regresión: valida ``top_k_final <= top_k_candidates``, ``candidates`` y ``chunk_id``."""
    c1 = make_retrieved(citation_id="C1", final_rank=1)
    c2_same_chunk = make_retrieved(citation_id="C2", final_rank=2)
    c2_other_chunk = make_retrieved(
        citation_id="C2",
        final_rank=2,
        chunk=make_chunk(unit_id="art-20", articulo="20"),
    )

    with pytest.raises(ValidationError):
        make_trace(top_k_candidates=2, top_k_final=3)

    with pytest.raises(ValidationError):
        make_trace(top_k_candidates=1, top_k_final=1, candidates=[c1, c2_other_chunk], final=[c1])

    with pytest.raises(ValidationError):
        make_trace(candidates=[c1], final=[c1, c2_same_chunk])

    # Todo fragmento en final debe existir en candidates (por chunk_id).
    with pytest.raises(ValidationError):
        make_trace(candidates=[c1], final=[c2_other_chunk])


def test_hybrid_rerank_consistency_regression() -> None:
    """Regresión: exige ``rerank_score``, ``max_rerank_score`` coherente y ``rerank_ms``."""
    # Puntuación máxima declarada incompatible con el fragmento real.
    low_chunk = make_retrieved(rerank_score=0.05)
    with pytest.raises(ValidationError):
        make_trace(
            final=[low_chunk],
            tau=0.5,
            max_rerank_score=0.99,
            gate_passed=True,
        )

    # Fragmento en final sin rerank_score.
    no_rerank = make_retrieved(rerank_score=None)
    with pytest.raises(ValidationError):
        make_trace(
            final=[no_rerank],
            tau=0.5,
            max_rerank_score=0.99,
            gate_passed=True,
        )

    # Sin latencia de rerank en hybrid_rerank.
    with pytest.raises(ValidationError):
        make_trace(latencies=StageLatencies(embed_ms=10.0, search_ms=5.0, rerank_ms=None))


@pytest.mark.parametrize("bad_str", ["", "   "], ids=["vacio", "solo_espacios"])
def test_retrieval_strings_reject_blank(bad_str: str) -> None:
    """Rechaza cadenas vacías o en blanco en filtros y modelos de ``RetrievalTrace``."""
    with pytest.raises(ValidationError) as f_exc:
        QueryFilters(articulo=bad_str)
    assert f_exc.value.errors()[0]["loc"] == ("articulo",)

    with pytest.raises(ValidationError) as emb_exc:
        make_trace(embedding_model=bad_str)
    assert emb_exc.value.errors()[0]["loc"] == ("embedding_model",)

    with pytest.raises(ValidationError) as rer_exc:
        make_trace(reranker_model=bad_str)
    assert rer_exc.value.errors()[0]["loc"] == ("reranker_model",)


@pytest.mark.parametrize(
    "bad_float",
    [math.nan, math.inf, -math.inf],
    ids=["nan", "inf_positivo", "inf_negativo"],
)
def test_retrieval_floats_reject_nan_and_inf(bad_float: float) -> None:
    """Rechaza ``NaN`` e infinitos en puntuaciones, umbrales y latencias de recuperación."""
    with pytest.raises(ValidationError):
        make_retrieved(dense_score=bad_float)
    with pytest.raises(ValidationError):
        make_retrieved(sparse_score=bad_float)
    with pytest.raises(ValidationError):
        make_retrieved(rrf_score=bad_float)
    with pytest.raises(ValidationError):
        make_retrieved(rerank_score=bad_float)
    with pytest.raises(ValidationError):
        StageLatencies(embed_ms=bad_float, search_ms=1.0, rerank_ms=1.0)
    with pytest.raises(ValidationError):
        StageLatencies(embed_ms=1.0, search_ms=bad_float, rerank_ms=1.0)
    with pytest.raises(ValidationError):
        StageLatencies(embed_ms=1.0, search_ms=1.0, rerank_ms=bad_float)
    with pytest.raises(ValidationError):
        make_trace(tau=bad_float)


def test_retrieval_trace_json_round_trip() -> None:
    """Verifica el round-trip JSON directo de ``RetrievalTrace`` y rechazo si se manipula."""
    trace = make_trace()
    restored = RetrievalTrace.model_validate_json(trace.model_dump_json())
    assert restored == trace

    # Un dump con ``citation_label`` manipulado anidado en el chunk se rechaza.
    tampered = trace.model_dump()
    tampered["final"][0]["chunk"]["citation_label"] = "DORA · Art. 99"
    with pytest.raises(ValidationError):
        RetrievalTrace(**tampered)
