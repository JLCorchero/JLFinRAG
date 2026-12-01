"""Tests de ``build_qdrant_filter`` y ``RetrievalSettings`` (T2.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from qdrant_client import models

from finrag.contracts.legal import Norma
from finrag.contracts.retrieval import QueryFilters
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.filters import build_qdrant_filter

# Variables que lee RetrievalSettings: se limpian para aislar los tests del entorno.
_SETTINGS_ENV = [
    "QDRANT_URL",
    "QDRANT_API_KEY",
    "QDRANT_TIMEOUT_S",
    "QDRANT_COLLECTION_ALIAS",
    "EMBEDDING_MODEL",
    "RERANKER_MODEL",
    "EMBED_DEVICE",
    "USE_FP16",
    "TOP_K_CANDIDATES",
    "TOP_K_FINAL",
    "RRF_K",
    "RERANK_MAX_LENGTH",
    "RERANK_BATCH_SIZE",
    "EMBED_BATCH_SIZE",
    "RERANK_TAU",
]


@pytest.fixture(autouse=True)
def _aislar_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    """Elimina las variables de ``RetrievalSettings`` para no depender del entorno."""
    for var in _SETTINGS_ENV:
        monkeypatch.delenv(var, raising=False)


def test_build_qdrant_filter_sin_filtros_es_none() -> None:
    """Sin ``normas`` ni ``articulo`` no hay filtro."""
    assert build_qdrant_filter(QueryFilters()) is None


def test_build_qdrant_filter_solo_normas() -> None:
    """``normas`` se traduce a un ``MatchAny`` sobre el campo ``norma``."""
    filtro = build_qdrant_filter(QueryFilters(normas=[Norma.DORA, Norma.MICA]))

    assert filtro is not None
    assert filtro.must is not None
    assert len(filtro.must) == 1

    cond = filtro.must[0]
    assert isinstance(cond, models.FieldCondition)
    assert cond.key == "norma"
    assert isinstance(cond.match, models.MatchAny)
    assert cond.match.any == ["DORA", "MICA"]


def test_build_qdrant_filter_solo_articulo() -> None:
    """``articulo`` se traduce a un ``MatchValue`` (normalizado) sobre ``articulo``."""
    filtro = build_qdrant_filter(QueryFilters(articulo="Art. 30"))

    assert filtro is not None
    assert filtro.must is not None
    assert len(filtro.must) == 1

    cond = filtro.must[0]
    assert isinstance(cond, models.FieldCondition)
    assert cond.key == "articulo"
    assert isinstance(cond.match, models.MatchValue)
    assert cond.match.value == "30"


def test_build_qdrant_filter_normas_y_articulo() -> None:
    """Con ambos criterios se genera un ``must`` con dos condiciones."""
    filtro = build_qdrant_filter(QueryFilters(normas=[Norma.DORA, Norma.MICA], articulo="Art. 30"))

    assert filtro is not None
    assert filtro.must is not None
    assert len(filtro.must) == 2

    norma_cond, articulo_cond = filtro.must
    assert isinstance(norma_cond, models.FieldCondition)
    assert norma_cond.key == "norma"
    assert isinstance(norma_cond.match, models.MatchAny)
    assert norma_cond.match.any == ["DORA", "MICA"]

    assert isinstance(articulo_cond, models.FieldCondition)
    assert articulo_cond.key == "articulo"
    assert isinstance(articulo_cond.match, models.MatchValue)
    assert articulo_cond.match.value == "30"


def test_settings_valores_por_defecto() -> None:
    """Sin entorno ni ``.env`` se aplican los valores por defecto del plan."""
    settings = RetrievalSettings(_env_file=None)

    assert settings.qdrant_url == "http://localhost:6333"
    assert settings.qdrant_api_key is None
    assert settings.qdrant_timeout_s == 60.0
    assert settings.qdrant_collection_alias == "finrag_chunks"
    assert settings.embedding_model == "BAAI/bge-m3"
    assert settings.reranker_model == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    assert settings.reranker_backend == "transformers"
    assert settings.rerank_max_length == 512
    assert settings.rerank_batch_size == 2
    assert settings.embed_device == "auto"
    assert settings.use_fp16 is False
    assert settings.top_k_candidates == 20
    assert settings.top_k_final == 5
    assert settings.rrf_k == 60
    assert settings.embed_batch_size == 8
    assert settings.rerank_tau is None


@pytest.mark.parametrize(
    ("variable", "atributo"),
    [("RERANK_TAU", "rerank_tau"), ("QDRANT_API_KEY", "qdrant_api_key")],
    ids=["rerank_tau", "qdrant_api_key"],
)
def test_settings_cadenas_vacias_como_none(
    monkeypatch: pytest.MonkeyPatch, variable: str, atributo: str
) -> None:
    """Las cadenas vacías de ``RERANK_TAU`` y ``QDRANT_API_KEY`` se tratan como ``None``."""
    monkeypatch.setenv(variable, "")
    settings = RetrievalSettings(_env_file=None)
    assert getattr(settings, atributo) is None


def test_settings_qdrant_url_vacia_usa_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    """P1-8: ``QDRANT_URL=""`` cae al valor por defecto ``http://localhost:6333``."""
    monkeypatch.setenv("QDRANT_URL", "")
    settings = RetrievalSettings(_env_file=None)
    assert settings.qdrant_url == "http://localhost:6333"


def test_settings_rerank_tau_fuera_de_rango(monkeypatch: pytest.MonkeyPatch) -> None:
    """``RERANK_TAU`` fuera de ``[0, 1]`` produce error."""
    monkeypatch.setenv("RERANK_TAU", "1.5")
    with pytest.raises(ValidationError):
        RetrievalSettings(_env_file=None)


def test_settings_top_k_final_mayor_que_candidatos() -> None:
    """``top_k_final > top_k_candidates`` produce error."""
    with pytest.raises(ValidationError):
        RetrievalSettings(top_k_final=21, top_k_candidates=20, _env_file=None)


def test_settings_top_k_candidates_supera_99() -> None:
    """``top_k_candidates`` por encima de 99 produce error."""
    with pytest.raises(ValidationError):
        RetrievalSettings(top_k_candidates=100, _env_file=None)


def test_settings_rrf_k_minimo() -> None:
    """``rrf_k`` debe ser ``>= 1``."""
    with pytest.raises(ValidationError):
        RetrievalSettings(rrf_k=0, _env_file=None)


def test_settings_top_k_candidatos_limite_99() -> None:
    """``top_k_candidates=99`` y ``top_k_final=99`` son válidos (frontera superior)."""
    settings = RetrievalSettings(top_k_candidates=99, top_k_final=99, _env_file=None)
    assert settings.top_k_candidates == 99
    assert settings.top_k_final == 99
