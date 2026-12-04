"""Tests de aceptación para T4.8c: reranker por defecto ``bge-reranker-v2-m3`` ``onnx-int8``."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from eval.config import load_tau_from_file

from finrag.contracts.retrieval import RetrievalMode
from finrag.retrieval.config import RetrievalSettings
from finrag.retrieval.pipeline import Retriever
from finrag.retrieval.reranker import OnnxInt8Reranker, TransformersReranker, build_reranker

_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_ca1_retrieval_settings_defaults_bge_onnx_int8() -> None:
    """CA1: ``RetrievalSettings`` usa ``bge-reranker-v2-m3`` ``onnx-int8`` y valores B4."""
    settings = RetrievalSettings(_env_file=None)

    assert settings.reranker_model == "BAAI/bge-reranker-v2-m3"
    assert settings.reranker_backend == "onnx-int8"
    assert settings.top_k_candidates == 10
    assert settings.rerank_batch_size == 2
    assert settings.rerank_max_length == 512
    assert settings.top_k_final == 5

    reranker = build_reranker(settings)
    assert isinstance(reranker, OnnxInt8Reranker)
    assert reranker.model_name == "BAAI/bge-reranker-v2-m3"
    assert reranker.batch_size == 2
    assert reranker.max_length == 512
    assert str(reranker.cache_dir).endswith("bge-reranker-v2-m3-int8")


def test_ca2_perfil_rapido_minilm_desde_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """CA2: con variables de entorno del perfil rápido se sirve MiniLM fp32."""
    monkeypatch.setenv("RERANKER_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    monkeypatch.setenv("RERANKER_BACKEND", "transformers")

    settings = RetrievalSettings(_env_file=None)
    assert settings.reranker_model == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    assert settings.reranker_backend == "transformers"

    reranker = build_reranker(settings)
    assert isinstance(reranker, TransformersReranker)
    assert reranker.model_name == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


def test_ca2_env_example_documenta_perfiles_y_tau() -> None:
    """CA2: ``.env.example`` documenta ambos perfiles, sus τ y ``eval/config/tau.json``."""
    env_text = (_REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    assert "RERANKER_MODEL=BAAI/bge-reranker-v2-m3" in env_text
    assert "RERANKER_BACKEND=onnx-int8" in env_text
    assert "TOP_K_CANDIDATES=10" in env_text
    assert "RERANK_TAU=0.1212" in env_text
    assert "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1" in env_text
    assert "0.2765" in env_text
    assert "eval/config/tau.json" in env_text


def test_ca3_makefile_y_env_example_tau_coherente() -> None:
    """CA3: ``Makefile`` y ``.env.example`` fijan τ = 0.1212 para el reranker por defecto."""
    makefile_text = (_REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    env_text = (_REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    assert "TAU ?= 0.1212" in makefile_text
    assert "TAU ?= 0.1\n" not in makefile_text
    assert "RERANK_TAU=0.1212" in env_text


def test_ca3_negativo_tau_json_sin_entrada_o_sin_tau_falla(tmp_path: Path) -> None:
    """CA3 (negativo): sin entrada en ``tau.json`` o sin ``tau`` explícito, falla sin fallback."""
    tau_json = _REPO_ROOT / "eval/config/tau.json"

    with pytest.raises(ValueError, match="modelo/inexistente"):
        load_tau_from_file(
            tau_json,
            reranker_model="modelo/inexistente",
            reranker_backend="onnx-int8",
        )

    with pytest.raises(FileNotFoundError):
        load_tau_from_file(
            tmp_path / "inexistente.json",
            reranker_model="BAAI/bge-reranker-v2-m3",
            reranker_backend="onnx-int8",
        )

    settings = RetrievalSettings(_env_file=None, rerank_tau=None)
    retriever = Retriever(MagicMock(), MagicMock(), settings)
    with pytest.raises(ValueError, match="umbral tau explícito"):
        retriever.retrieve("¿Qué exige DORA?", mode=RetrievalMode.HYBRID_RERANK, tau=None)
