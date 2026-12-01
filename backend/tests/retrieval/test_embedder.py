"""Tests del embedder y de los dobles (Fase 2, T2.3)."""

from __future__ import annotations

import math

import pytest

from finrag.contracts.legal import UnitType
from finrag.retrieval.embedding_cache import corpus_embedding_key, subset_tag
from tests.retrieval.fakes import FakeEmbedder


def test_fake_embedder_es_determinista() -> None:
    """Dos llamadas idénticas producen el mismo resultado."""
    embedder = FakeEmbedder()
    assert embedder.encode_query("notificación de incidentes") == embedder.encode_query(
        "notificación de incidentes"
    )
    assert embedder.encode_documents(["a", "b"]) == embedder.encode_documents(["a", "b"])


def test_fake_embedder_denso_norma_uno() -> None:
    """El vector denso tiene norma L2 ≈ 1."""
    embedder = FakeEmbedder(dim=16)
    emb = embedder.encode_query("resiliencia operativa digital")
    norma = math.sqrt(sum(v * v for v in emb.dense))
    assert norma == pytest.approx(1.0, abs=1e-9)
    assert len(emb.dense) == 16


def test_fake_embedder_disperso_vacio_para_texto_sin_palabras() -> None:
    """Un texto sin palabras devuelve disperso vacío sin errores."""
    emb = FakeEmbedder().encode_query("???")
    assert emb.sparse_indices == ()
    assert emb.sparse_values == ()


def test_fake_embedder_textos_con_palabras_comunes_comparten_indices() -> None:
    """Palabras compartidas comparten índices dispersos y están ordenados."""
    embedder = FakeEmbedder()
    emb_a = embedder.encode_query("riesgo operativo")
    emb_b = embedder.encode_query("riesgo financiero")

    assert "riesgo" in "riesgo operativo"
    # El índice de la palabra compartida "riesgo" aparece en ambos.
    palabra_riesgo = {  # índices de cada palabra aislada
        "operativo": set(embedder.encode_query("operativo").sparse_indices),
        "riesgo": set(embedder.encode_query("riesgo").sparse_indices),
        "financiero": set(embedder.encode_query("financiero").sparse_indices),
    }
    assert palabra_riesgo["riesgo"] & set(emb_a.sparse_indices)
    assert palabra_riesgo["riesgo"] & set(emb_b.sparse_indices)

    # Ordenados ascendentemente y sin duplicados.
    assert emb_a.sparse_indices == tuple(sorted(emb_a.sparse_indices))
    assert len(emb_a.sparse_indices) == len(set(emb_a.sparse_indices))


def test_fake_embedder_pesos_dispersos_positivos() -> None:
    """Los pesos dispersos son > 0 y con la misma longitud que los índices."""
    emb = FakeEmbedder().encode_query("a b c")
    assert len(emb.sparse_indices) == len(emb.sparse_values)
    assert all(v > 0 for v in emb.sparse_values)


def test_subset_tag_difiere_con_y_sin_considerandos() -> None:
    """El identificador del subconjunto cambia al excluir los considerandos."""
    con_considerandos = subset_tag(frozenset())
    sin_considerandos = subset_tag(frozenset({UnitType.CONSIDERANDO}))
    assert con_considerandos != sin_considerandos


def test_subset_tag_es_determinista_e_independiente_del_orden() -> None:
    """Mismo conjunto (aunque el ``frozenset`` no tenga orden) da la misma etiqueta."""
    a = subset_tag(frozenset({UnitType.CONSIDERANDO, UnitType.ANEXO}))
    b = subset_tag(frozenset({UnitType.ANEXO, UnitType.CONSIDERANDO}))
    assert a == b
    assert len(a) == 6


@pytest.mark.parametrize(
    "campo",
    ["chunks_sha256", "model_name", "precision", "doc_max_length", "subset"],
)
def test_corpus_embedding_key_cambia_con_cada_argumento(campo: str) -> None:
    """La clave cambia si varía cualquiera de sus cinco argumentos."""
    base = {
        "chunks_sha256": "abc123",
        "model_name": "BAAI/bge-m3",
        "precision": "fp32",
        "doc_max_length": 1024,
        "subset": "d1e2f3",
    }
    clave = corpus_embedding_key(**base)

    if campo == "chunks_sha256":
        base[campo] = "def456"
    elif campo == "model_name":
        base[campo] = "otro/modelo"
    elif campo == "precision":
        base[campo] = "fp16"
    elif campo == "doc_max_length":
        base[campo] = 512
    else:
        base[campo] = "aabbcc"

    assert corpus_embedding_key(**base) != clave
    assert len(clave) == 16


@pytest.mark.models
def test_bge_m3_embedder_denso_y_disperso() -> None:
    """``BgeM3Embedder`` real: dim 1024, norma ≈ 1 y disperso no vacío.

    Marcado ``models``: carga los pesos de Hugging Face y solo se ejecuta en el
    contenedor ``ml`` (Linux CPU), no en el Mac.
    """
    from finrag.retrieval.embedder import BgeM3Embedder

    embedder = BgeM3Embedder()
    emb = embedder.encode_query("notificación de incidentes graves")

    assert embedder.dim == 1024
    assert len(emb.dense) == 1024
    norma = math.sqrt(sum(v * v for v in emb.dense))
    assert norma == pytest.approx(1.0, abs=1e-3)
    assert emb.sparse_indices
    assert len(emb.sparse_indices) == len(emb.sparse_values)
    assert all(v > 0 for v in emb.sparse_values)


def test_bge_m3_precision_cpu_siempre_fp32() -> None:
    """P2-2: en CPU, ``precision`` reporta ``fp32`` aunque ``use_fp16=True``."""
    from finrag.retrieval.embedder import BgeM3Embedder

    embedder = BgeM3Embedder(device="cpu", use_fp16=True)
    assert embedder.precision == "fp32"


def test_bge_m3_to_embedded_texts_valida_dim_y_finitud() -> None:
    """P2-2: ``_to_embedded_texts`` rechaza dimensiones incorrectas y ``NaN``."""
    from finrag.retrieval.embedder import BgeM3Embedder

    embedder = BgeM3Embedder(device="cpu", use_fp16=False)
    embedder.dim = 2

    validos = embedder._to_embedded_texts(
        {"dense_vecs": [[0.6, 0.8]], "lexical_weights": [{"10": 0.5, "2": 0.0}]}
    )
    assert validos[0].dense == (0.6, 0.8)
    assert validos[0].sparse_indices == (10,)

    with pytest.raises(ValueError, match="dimensión densa"):
        embedder._to_embedded_texts({"dense_vecs": [[1.0, 2.0, 3.0]], "lexical_weights": [{}]})

    with pytest.raises(ValueError, match="no finitos"):
        embedder._to_embedded_texts({"dense_vecs": [[float("nan"), 0.0]], "lexical_weights": [{}]})

    with pytest.raises(ValueError, match="peso disperso no finito"):
        embedder._to_embedded_texts(
            {"dense_vecs": [[1.0, 0.0]], "lexical_weights": [{"1": float("inf")}]}
        )
