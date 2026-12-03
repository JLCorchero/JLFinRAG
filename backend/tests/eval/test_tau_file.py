"""Tests sin red para lectura de ``tau.json`` por modelo y backend de reranker (T4.7b)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from eval.config import load_tau_from_file
from eval.run import main
from tests.eval.test_run import _default_fake_retriever, _make_cases

from finrag.contracts.eval import EvalReport


def _write_real_format_tau(path: Path) -> Path:
    payload = {
        "frozen_at": "2026-12-02",
        "default": "mmarco-mminilmv2-l12-h384-v1_transformers",
        "rerankers": {
            "mmarco-mminilmv2-l12-h384-v1_transformers": {
                "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
                "reranker_backend": "transformers",
                "tau": 0.2764569952316234,
            },
            "bge-reranker-v2-m3_onnx-int8": {
                "reranker_model": "BAAI/bge-reranker-v2-m3",
                "reranker_backend": "onnx-int8",
                "tau": 0.12124303213975837,
            },
            "bge-reranker-v2-m3_transformers": {
                "reranker_model": "BAAI/bge-reranker-v2-m3",
                "reranker_backend": "transformers",
                "tau": 0.1212020807648883,
            },
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_ca5_load_tau_formato_real_por_modelo_y_backend(tmp_path: Path) -> None:
    """CA5: ``load_tau_from_file`` resuelve ``default`` y entradas por modelo+backend."""
    tau_path = _write_real_format_tau(tmp_path / "tau.json")

    assert load_tau_from_file(tau_path) == pytest.approx(0.2764569952316234)
    assert load_tau_from_file(
        tau_path,
        reranker_model="BAAI/bge-reranker-v2-m3",
        reranker_backend="onnx-int8",
    ) == pytest.approx(0.12124303213975837)
    assert load_tau_from_file(
        tau_path,
        reranker_model="BAAI/bge-reranker-v2-m3",
        reranker_backend="transformers",
    ) == pytest.approx(0.1212020807648883)


def test_ca5_modelo_ambiguo_sin_backend_lanza_error(tmp_path: Path) -> None:
    """CA5 (negativo): modelo con varias entradas sin ``reranker_backend`` lanza error."""
    tau_path = _write_real_format_tau(tmp_path / "tau.json")

    with pytest.raises(ValueError) as exc_info:
        load_tau_from_file(tau_path, reranker_model="BAAI/bge-reranker-v2-m3")

    msg = str(exc_info.value).replace(str(tau_path), "<path>")
    assert "BAAI/bge-reranker-v2-m3" in msg
    assert "onnx-int8" in msg
    assert "transformers" in msg


def test_ca5_reranker_sin_coincidencia_no_hace_fallback_silencioso(tmp_path: Path) -> None:
    """CA5 (negativo): sin coincidencia lanza error claro, sin volver a ``default``."""
    tau_path = _write_real_format_tau(tmp_path / "tau.json")

    with pytest.raises(ValueError) as exc_info1:
        load_tau_from_file(
            tau_path,
            reranker_model="modelo/inexistente",
            reranker_backend="transformers",
        )
    msg1 = str(exc_info1.value).replace(str(tau_path), "<path>")
    assert "valor numérico" not in msg1
    assert "modelo/inexistente" in msg1
    assert "transformers" in msg1

    with pytest.raises(ValueError) as exc_info2:
        load_tau_from_file(
            tau_path,
            reranker_model="BAAI/bge-reranker-v2-m3",
            reranker_backend="flag",
        )
    msg2 = str(exc_info2.value).replace(str(tau_path), "<path>")
    assert "valor numérico" not in msg2
    assert "BAAI/bge-reranker-v2-m3" in msg2
    assert "flag" in msg2


def test_ca5_formatos_anteriores_siguen_funcionando(tmp_path: Path) -> None:
    """CA5: compatibilidad con ``tau`` en raíz y ``by_reranker``."""
    flat_path = tmp_path / "flat.json"
    flat_path.write_text(json.dumps({"tau": 0.42}), encoding="utf-8")
    assert load_tau_from_file(flat_path) == pytest.approx(0.42)
    assert load_tau_from_file(flat_path, reranker_model="cualquiera") == pytest.approx(0.42)

    legacy_path = tmp_path / "legacy.json"
    legacy_path.write_text(
        json.dumps(
            {
                "tau": 0.42,
                "by_reranker": {
                    "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1": {"tau": 0.61},
                },
            }
        ),
        encoding="utf-8",
    )
    assert load_tau_from_file(legacy_path) == pytest.approx(0.42)
    assert load_tau_from_file(
        legacy_path, reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    ) == pytest.approx(0.61)


def test_ca5_eval_run_cli_tau_file_pasa_backend(tmp_path: Path) -> None:
    """CA5: ``eval.run --tau-file`` pasa ``reranker_backend`` a ``load_tau_from_file``."""
    tau_path = _write_real_format_tau(tmp_path / "tau.json")
    cases = _make_cases()
    dset_path = tmp_path / "smoke.jsonl"
    dset_path.write_text("\n".join(c.model_dump_json() for c in cases) + "\n", encoding="utf-8")
    out_dir = tmp_path / "cli_out"

    from eval import run as run_mod

    orig_builder = run_mod._build_real_retriever
    run_mod._build_real_retriever = lambda settings, *, mode: (_default_fake_retriever(), None)  # type: ignore[assignment]
    try:
        rc = main(
            [
                "--dataset",
                str(dset_path),
                "--split",
                "test",
                "--mode",
                "hybrid_rerank",
                "--reranker-model",
                "BAAI/bge-reranker-v2-m3",
                "--reranker-backend",
                "onnx-int8",
                "--tau-file",
                str(tau_path),
                "--retrieval-only",
                "--out",
                str(out_dir),
            ]
        )
    finally:
        run_mod._build_real_retriever = orig_builder

    assert rc == 0
    json_files = list(out_dir.glob("*.json"))
    assert len(json_files) == 1
    report = EvalReport.model_validate_json(json_files[0].read_text(encoding="utf-8"))
    assert report.tau == pytest.approx(0.12124303213975837)
