"""Tests unitarios de ``bench`` (percentiles y parseo de argumentos, sin modelos) — T2.8."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from finrag.retrieval.__main__ import (
    _run_bench,
    _run_bench_rerank,
    build_parser,
    compute_overlength_report,
    percentile,
    run_rerank_benchmark,
)
from tests.retrieval.fakes import FakeReranker


def test_percentile_calculo_y_validaciones() -> None:
    """Calcula p50/p95 por interpolación lineal y valida entradas inválidas."""
    valores = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentile(valores, 0) == pytest.approx(10.0)
    assert percentile(valores, 50) == pytest.approx(30.0)
    assert percentile(valores, 95) == pytest.approx(48.0)
    assert percentile(valores, 100) == pytest.approx(50.0)

    assert percentile([7.5], 95) == pytest.approx(7.5)

    with pytest.raises(ValueError, match="vacía"):
        percentile([], 50)
    with pytest.raises(ValueError, match="percentil"):
        percentile([1.0], 101)


def test_bench_parse_args_por_defecto_y_personalizados() -> None:
    """Verifica el parseo de argumentos de ``bench``."""
    parser = build_parser()

    args_def = parser.parse_args(["bench"])
    assert args_def.comando == "bench"
    assert args_def.device == "cpu"
    assert args_def.threads is None
    assert args_def.repeat == 3
    assert args_def.rerank_max_length == 640
    assert args_def.tau == 0.0
    assert args_def.json is False

    args_custom = parser.parse_args(
        [
            "bench",
            "--device",
            "cpu",
            "--threads",
            "2",
            "--repeat",
            "5",
            "--rerank-max-length",
            "640",
            "--tau",
            "0.25",
            "--json",
        ]
    )
    assert args_custom.threads == 2
    assert args_custom.repeat == 5
    assert args_custom.rerank_max_length == 640
    assert args_custom.tau == 0.25
    assert args_custom.json is True


def test_bench_threads_menor_que_uno_lanza_value_error() -> None:
    """P2-1: ``--threads 0`` o negativo lanza ``ValueError``."""
    args = build_parser().parse_args(["bench", "--threads", "0"])
    with pytest.raises(ValueError, match="--threads debe ser >= 1"):
        _run_bench(args)


def test_search_norma_invalida_rechazada_por_argparse() -> None:
    """P2-1: ``--norma`` solo acepta valores válidos de ``Norma``."""
    parser = build_parser()
    args = parser.parse_args(["search", "consulta", "--norma", "DORA"])
    assert args.norma == ["DORA"]

    with pytest.raises(SystemExit):
        parser.parse_args(["search", "consulta", "--norma", "NORMA_INEXISTENTE"])


def test_bench_rerank_y_export_parse_args() -> None:
    """Verifica el parseo de argumentos de ``bench-rerank`` y ``export-bench-pairs``."""
    parser = build_parser()

    args_def = parser.parse_args(["bench-rerank"])
    assert args_def.comando == "bench-rerank"
    assert args_def.backend == "flag"
    assert args_def.model == "BAAI/bge-reranker-v2-m3"
    assert args_def.top_k_candidates == 20
    assert args_def.batch_size is None
    assert args_def.per_channel is False
    assert args_def.threads is None
    assert args_def.repeat == 3
    assert args_def.max_length == 640
    assert args_def.json is False

    args_custom = parser.parse_args(
        [
            "bench-rerank",
            "--pairs",
            "pares.json",
            "--backend",
            "onnx-int8",
            "--model",
            "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
            "--top-k-candidates",
            "10",
            "--batch-size",
            "4",
            "--per-channel",
            "--threads",
            "2",
            "--repeat",
            "2",
            "--max-length",
            "512",
            "--json",
        ]
    )
    assert str(args_custom.pairs) == "pares.json"
    assert args_custom.backend == "onnx-int8"
    assert args_custom.model == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    assert args_custom.top_k_candidates == 10
    assert args_custom.batch_size == 4
    assert args_custom.per_channel is True
    assert args_custom.threads == 2
    assert args_custom.repeat == 2
    assert args_custom.max_length == 512
    assert args_custom.json is True

    with pytest.raises(SystemExit):
        parser.parse_args(["bench-rerank", "--top-k-candidates", "15"])

    args_exp = parser.parse_args(["export-bench-pairs"])
    assert args_exp.comando == "export-bench-pairs"


def test_run_rerank_benchmark_agregacion_y_calidad() -> None:
    """``run_rerank_benchmark`` calienta, recorta a ``top_k_candidates`` y mide hits en top-5."""

    class _CountingFakeReranker(FakeReranker):
        def __init__(self) -> None:
            self.calls: list[int] = []
            self.load_calls = 0

        def load(self) -> None:
            self.load_calls += 1

        def score(self, query: str, passages):
            self.calls.append(len(passages))
            return super().score(query, passages)

    pairs_data = [
        {
            "id": "q1",
            "query": "incidentes graves",
            "expected_article_ids": ["DORA:art-19"],
            "candidates": [
                {"chunk_id": "c1", "article_id": "OTRO:1", "embedding_text": "texto sin relacion"},
                {
                    "chunk_id": "c2",
                    "article_id": "DORA:art-19",
                    "embedding_text": "notificacion de incidentes graves",
                },
                {"chunk_id": "c3", "article_id": "OTRO:2", "embedding_text": "custodia"},
            ],
        },
        {
            "id": "q2",
            "query": "copias seguridad",
            "expected_article_ids": ["DORA:art-12"],
            "candidates": [
                {"chunk_id": "c4", "article_id": "OTRO:3", "embedding_text": "nada"},
                {"chunk_id": "c5", "article_id": "OTRO:4", "embedding_text": "tampoco"},
                {
                    "chunk_id": "c6",
                    "article_id": "DORA:art-12",
                    "embedding_text": "copias seguridad",
                },
            ],
        },
    ]

    reranker = _CountingFakeReranker()
    res = run_rerank_benchmark(pairs_data, reranker, top_k_candidates=2, repeat=2)

    # 1 llamada de calentamiento + 2 consultas * 2 repeticiones = 5 llamadas, todas de 2 candidatos.
    assert reranker.load_calls == 1
    assert reranker.calls == [2, 2, 2, 2, 2]
    assert res["samples"] == 4
    assert res["queries"] == 2
    assert res["load_ms"] >= 0.0
    assert res["first_inference_ms"] >= 0.0
    assert res["cold_start_ms"] == pytest.approx(res["load_ms"] + res["first_inference_ms"])
    assert res["rerank_p50_ms"] >= 0.0
    assert res["rerank_p95_ms"] >= res["rerank_p50_ms"]
    assert res["peak_rss_mb"] > 0.0
    assert res["peak_rss_children_mb"] >= 0.0
    assert isinstance(res["cpu_model"], str) and res["cpu_model"]
    assert isinstance(res["cpu_flags_vnni"], bool)
    assert isinstance(res["nproc"], int) and res["nproc"] >= 1
    # q1 acierta (c2 en top-2); q2 falla porque DORA:art-12 estaba en posición 3 y top_k=2.
    assert res["quality"] == {"top5_hits": 1, "total_queries": 2}
    assert res["per_query"] == [
        {"query": "incidentes graves", "hit": True, "best_expected_rank": 1},
        {"query": "copias seguridad", "hit": False, "best_expected_rank": None},
    ]


def test_run_rerank_benchmark_best_expected_rank_fuera_de_top5() -> None:
    """``per_query`` registra ``best_expected_rank > 5`` y ``hit=False`` si cae tras el 5.º."""
    candidates = [
        {
            "chunk_id": f"c{i}",
            "article_id": f"OTRO:{i}",
            "embedding_text": " ".join(["palabra"] * (7 - i)),
        }
        for i in range(6)
    ]
    candidates.append({"chunk_id": "c_exp", "article_id": "DORA:art-19", "embedding_text": "z"})
    pairs_data = [
        {
            "id": "q_miss",
            "query": "palabra",
            "expected_article_ids": ["DORA:art-19"],
            "candidates": candidates,
        }
    ]
    res = run_rerank_benchmark(pairs_data, FakeReranker(), top_k_candidates=7, repeat=1)
    assert res["quality"] == {"top5_hits": 0, "total_queries": 1}
    assert res["per_query"] == [{"query": "palabra", "hit": False, "best_expected_rank": 7}]


def test_bench_rerank_validaciones_threads_y_repeat() -> None:
    """``--threads 0``, ``--repeat 0``, ``--batch-size 0``, modelo en flag y per-channel."""
    args_threads = build_parser().parse_args(["bench-rerank", "--threads", "0"])
    with pytest.raises(ValueError, match="--threads debe ser >= 1"):
        _run_bench_rerank(args_threads)

    args_repeat = build_parser().parse_args(["bench-rerank", "--repeat", "0"])
    with pytest.raises(ValueError, match="--repeat debe ser >= 1"):
        _run_bench_rerank(args_repeat)

    args_bs = build_parser().parse_args(["bench-rerank", "--batch-size", "0"])
    with pytest.raises(ValueError, match="--batch-size debe ser >= 1"):
        _run_bench_rerank(args_bs)

    args_flag_model = build_parser().parse_args(
        ["bench-rerank", "--backend", "flag", "--model", "otro/modelo"]
    )
    with pytest.raises(ValueError, match="flag"):
        _run_bench_rerank(args_flag_model)

    args_pc = build_parser().parse_args(
        ["bench-rerank", "--backend", "transformers", "--per-channel"]
    )
    with pytest.raises(ValueError, match="--per-channel"):
        _run_bench_rerank(args_pc)


def test_overlength_report_pares_y_corpus_con_tokenizer_falso(tmp_path: Path) -> None:
    """``overlength-report`` cuenta pares > N y distribución de chunks con tokenizer falso."""
    parser = build_parser()
    args = parser.parse_args(
        [
            "overlength-report",
            "--pairs",
            "pares.json",
            "--model",
            "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
            "--max-length",
            "512",
            "--json",
        ]
    )
    assert args.comando == "overlength-report"
    assert args.max_length == 512
    assert args.json is True

    class _FakeTokenizer:
        def __call__(self, texts_a, texts_b=None, **_kwargs):
            if texts_b is None:
                return {"input_ids": [[1] * len(t.split()) for t in texts_a]}
            return {
                "input_ids": [
                    [1] * (len(a.split()) + len(b.split()) + 3)
                    for a, b in zip(texts_a, texts_b, strict=True)
                ]
            }

    pairs_data = [
        {
            "query": "uno dos",
            "candidates": [
                {"embedding_text": "tres cuatro"},  # 2 + 2 + 3 = 7 tokens (<= 10)
                {"embedding_text": " ".join(["pal"] * 9)},  # 2 + 9 + 3 = 14 tokens (> 10)
            ],
        }
    ]

    # Sin chunks en disco -> corpus_chunks es None.
    rep_no_chunks = compute_overlength_report(
        pairs_data,
        _FakeTokenizer(),
        max_length=10,
        chunks_path=tmp_path / "missing.jsonl",
    )
    assert rep_no_chunks["pairs"]["total"] == 2
    assert rep_no_chunks["pairs"]["overlength"] == 1
    assert rep_no_chunks["pairs"]["overlength_pct"] == pytest.approx(50.0)
    assert rep_no_chunks["pairs"]["max_tokens"] == 14
    assert rep_no_chunks["corpus_chunks"] is None

    # Con chunks en disco -> informa p50/p95/max y % > 512 tokens.
    chunks_file = tmp_path / "chunks.jsonl"
    chunks_file.write_text(
        "\n".join(
            [
                '{"embedding_text": "' + " ".join(["w"] * 100) + '"}',
                '{"embedding_text": "' + " ".join(["w"] * 520) + '"}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    rep_with_chunks = compute_overlength_report(
        pairs_data,
        _FakeTokenizer(),
        max_length=10,
        chunks_path=chunks_file,
    )
    chunks_stats = rep_with_chunks["corpus_chunks"]
    assert chunks_stats is not None
    assert chunks_stats["total"] == 2
    assert chunks_stats["over_512"] == 1
    assert chunks_stats["over_512_pct"] == pytest.approx(50.0)
    assert chunks_stats["max_tokens"] == 520
    assert SimpleNamespace(**chunks_stats).p50_tokens == pytest.approx(310.0)
