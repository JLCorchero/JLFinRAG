"""Tests para la generación determinista de ABLATION.md desde un manifiesto YAML."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from eval.ablation import AblationError, generate_ablation_markdown, main

from finrag.contracts.eval import (
    AbstentionMetrics,
    EvalCaseResult,
    EvalCategory,
    EvalReport,
    EvalSplit,
    GenerationMetrics,
    LatencyMetrics,
    MetricCI,
    RetrievalMetrics,
)
from finrag.contracts.retrieval import RetrievalMode


def _make_report(
    *,
    run_id: str,
    mode: RetrievalMode = RetrievalMode.HYBRID_RERANK,
    split: EvalSplit = EvalSplit.TEST,
    dataset_version: str = "v1-test",
    tau: float | None = 0.1212,
    reranker_model: str | None = "BAAI/bge-reranker-v2-m3",
    generator_provider: str | None = "groq",
    llm_model: str | None = "openai/gpt-oss-20b",
    judge_provider: str | None = "anthropic",
    judge_llm_model: str | None = "claude-haiku-5-5",
    git_sha: str | None = "2b36fb6",
    with_generation: bool = True,
    with_ragas: bool = True,
    with_ci: bool = True,
    det_failures: list[str] | None = None,
) -> EvalReport:
    if mode is not RetrievalMode.HYBRID_RERANK:
        tau = None
        reranker_model = None

    generation = None
    if with_generation:
        generation = GenerationMetrics(
            faithfulness=0.91 if with_ragas else None,
            answer_relevancy=0.74 if with_ragas else None,
            citation_precision=0.85,
            citation_recall=0.83,
        )

    cis: dict[str, MetricCI] = {}
    if with_ci:
        cis["recall_at_5"] = MetricCI(low=0.8625, high=0.975)
        cis["abstention_f1"] = MetricCI(low=0.72, high=0.96)

    return EvalReport(
        run_id=run_id,
        created_at=datetime(2026, 12, 4, 10, 0, tzinfo=UTC),
        git_sha=git_sha,
        dataset_version=dataset_version,
        split=split,
        mode=mode,
        tau=tau,
        embedding_model="BAAI/bge-m3",
        reranker_model=reranker_model,
        llm_model=llm_model,
        generator_provider=generator_provider,
        judge_provider=judge_provider if (with_generation and with_ragas) else None,
        judge_llm_model=judge_llm_model if (with_generation and with_ragas) else None,
        n_cases=1,
        retrieval=RetrievalMetrics(recall_at_5=0.925, mrr=0.9625, ndcg_at_5=0.9021),
        generation=generation,
        abstention=AbstentionMetrics(precision=0.76, recall=1.0, f1=0.8649),
        latency=LatencyMetrics(p50_ms=520.0, p95_ms=1100.0),
        confidence_intervals=cis,
        deterministic_generation_failures=det_failures or [],
        per_case=[
            EvalCaseResult(
                case_id="LKP-001",
                category=EvalCategory.LOOKUP,
                retrieved_article_ids=["DORA:art-19"],
                abstained=False,
                abstention_reason=None,
                correct_behavior=True,
                cited_article_ids=["DORA:art-19"],
                max_rerank_score=0.95 if mode is RetrievalMode.HYBRID_RERANK else None,
                latency_ms=520.0,
            )
        ],
    )


def _write_report(reports_dir: Path, report: EvalReport) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"{report.run_id}.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")


def _write_manifest(path: Path, data: dict[str, object]) -> None:
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _parse_section_table(md: str, heading: str) -> dict[str, dict[str, str]]:
    """Extrae las filas de la tabla Markdown bajo ``heading`` indexadas por la primera celda."""
    lines = md.splitlines()
    in_section = False
    table_lines: list[str] = []
    for line in lines:
        if line.strip().startswith("## "):
            if in_section:
                break
            in_section = line.strip() == heading
            continue
        if in_section and line.strip().startswith("|"):
            table_lines.append(line.strip())

    assert len(table_lines) >= 3, f"Falta tabla Markdown en la sección {heading}"
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows: dict[str, dict[str, str]] = {}
    for row_line in table_lines[2:]:
        cells = [cell.strip() for cell in row_line.strip("|").split("|")]
        assert len(cells) == len(headers), f"Número de celdas inesperado en {row_line}"
        row_dict = dict(zip(headers, cells, strict=True))
        key = cells[0].strip("`")
        rows[key] = row_dict
    return rows


def test_ablation_generates_level_a_b_pending_missing_and_notes(tmp_path: Path) -> None:
    """Genera Nivel A, Nivel B, filas pendientes, '—' para None y Notas metodológicas."""
    reports_dir = tmp_path / "reports"
    _write_report(
        reports_dir,
        _make_report(
            run_id="run_a1_dense",
            mode=RetrievalMode.DENSE,
            with_generation=False,
            with_ragas=False,
            git_sha="abc1111",
        ),
    )
    _write_report(
        reports_dir,
        _make_report(
            run_id="run_a3_minilm",
            mode=RetrievalMode.HYBRID_RERANK,
            reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
            tau=0.5,
            with_generation=False,
            with_ragas=False,
            git_sha="abc2222",
        ),
    )
    _write_report(
        reports_dir,
        _make_report(
            run_id="run_b1_dense",
            mode=RetrievalMode.DENSE,
            with_generation=True,
            with_ragas=False,
            det_failures=["LKP-009"],
            git_sha="bbb1111",
        ),
    )
    _write_report(
        reports_dir,
        _make_report(
            run_id="run_b5_bge",
            mode=RetrievalMode.HYBRID_RERANK,
            with_generation=True,
            with_ragas=True,
            det_failures=[],
            git_sha="bbb5555",
        ),
    )

    manifest = {
        "notas": [
            "Split test fijo de 56 casos; tau calibrado en split calibration.",
            "Coste 0 EUR: Groq como generador y Claude Haiku como juez RAGAS.",
        ],
        "filas": [
            {
                "nivel": "A",
                "fila": "A1",
                "etiqueta": "Dense solo",
                "run_id": "run_a1_dense",
                "nota": "baseline",
            },
            {
                "nivel": "A",
                "fila": "A3",
                "etiqueta": "MiniLM fp32",
                "run_id": "run_a3_minilm",
                "nota": "reranker ligero",
            },
            {
                "nivel": "A",
                "fila": "A6",
                "etiqueta": "Variante pendiente",
                "run_id": None,
                "nota": "por ejecutar",
            },
            {
                "nivel": "B",
                "fila": "B1",
                "etiqueta": "Dense E2E sin RAGAS",
                "run_id": "run_b1_dense",
                "nota": "sin juez",
            },
            {
                "nivel": "B",
                "fila": "B5",
                "etiqueta": "Hibrido + BGE onnx-int8",
                "run_id": "run_b5_bge",
                "nota": "configuracion final",
            },
        ],
    }
    manifest_path = tmp_path / "ablation_manifest.yaml"
    _write_manifest(manifest_path, manifest)

    md = generate_ablation_markdown(manifest_path=manifest_path, reports_dir=reports_dir)

    assert "## Nivel A" in md
    assert "## Nivel B" in md
    assert "## Notas metodológicas" in md

    table_a = _parse_section_table(md, "## Nivel A")
    table_b = _parse_section_table(md, "## Nivel B")

    assert set(table_a.keys()) == {"A1", "A3", "A6"}
    assert set(table_b.keys()) == {"B1", "B5"}

    # Verificamos filas, metadatos e IC95 con formato exacto en Nivel A
    assert "run_a1_dense" in table_a["A1"]["run_id"]
    assert "abc1111" in table_a["A1"]["git_sha"]
    assert table_a["A1"]["Recall@5 [IC95]"] == "0.9250 [0.8625, 0.9750]"
    assert table_a["A1"]["Abstention F1 [IC95]"] == "0.8649 [0.7200, 0.9600]"

    assert "run_a3_minilm" in table_a["A3"]["run_id"]
    assert "abc2222" in table_a["A3"]["git_sha"]
    assert "pendiente" in table_a["A6"]["run_id"].lower()

    # Verificamos Nivel B celda a celda: B1 con RAGAS None -> '—', nunca 0, y det_gen_failures
    b1 = table_b["B1"]
    assert "run_b1_dense" in b1["run_id"]
    assert "bbb1111" in b1["git_sha"]
    assert b1["Faithfulness"] == "—"
    assert b1["Answer Rel."] == "—"
    metric_cols_b1 = [
        b1["Recall@5"],
        b1["Citation Prec."],
        b1["Citation Rec."],
        b1["Abstention F1"],
        b1["Faithfulness"],
        b1["Answer Rel."],
        b1["P50 (ms)"],
        b1["P95 (ms)"],
    ]
    assert all(val not in {"0", "0.0", "0.0000"} for val in metric_cols_b1)
    assert "1" in b1["det_gen_failures"] and "LKP-009" in b1["det_gen_failures"]

    b5 = table_b["B5"]
    assert "run_b5_bge" in b5["run_id"]
    assert "bbb5555" in b5["git_sha"]
    assert b5["det_gen_failures"] == "—"

    # Notas metodológicas pegadas tal cual
    for nota in manifest["notas"]:
        assert nota in md


def test_ablation_is_deterministic_byte_for_byte(tmp_path: Path) -> None:
    """Dos ejecuciones seguidas con la misma entrada producen exactamente los mismos bytes."""
    reports_dir = tmp_path / "reports"
    _write_report(reports_dir, _make_report(run_id="run_det_1"))

    manifest_path = tmp_path / "manifest.yaml"
    _write_manifest(
        manifest_path,
        {
            "notas": ["Nota determinista."],
            "filas": [
                {
                    "nivel": "A",
                    "fila": "A1",
                    "etiqueta": "Run 1",
                    "run_id": "run_det_1",
                    "nota": "",
                }
            ],
        },
    )

    out1 = tmp_path / "out1.md"
    out2 = tmp_path / "out2.md"

    rc1 = main(
        ["--manifest", str(manifest_path), "--out", str(out1), "--reports-dir", str(reports_dir)]
    )
    rc2 = main(
        ["--manifest", str(manifest_path), "--out", str(out2), "--reports-dir", str(reports_dir)]
    )

    assert rc1 == 0
    assert rc2 == 0
    assert out1.read_bytes() == out2.read_bytes()


def test_ablation_rejects_missing_or_non_final_run_id(tmp_path: Path) -> None:
    """Falla nombrando la fila si el run_id no existe en reports/ o solo está en runs/."""
    reports_dir = tmp_path / "reports"
    # Solo existe en reports/runs/ (NO FINAL)
    _write_report(reports_dir / "runs", _make_report(run_id="run_solo_no_final"))

    manifest_path = tmp_path / "manifest.yaml"
    _write_manifest(
        manifest_path,
        {
            "notas": [],
            "filas": [
                {
                    "nivel": "A",
                    "fila": "A4",
                    "etiqueta": "No final",
                    "run_id": "run_solo_no_final",
                    "nota": "",
                }
            ],
        },
    )

    with pytest.raises(AblationError, match="A4"):
        generate_ablation_markdown(manifest_path=manifest_path, reports_dir=reports_dir)


def test_ablation_rejects_duplicate_fila(tmp_path: Path) -> None:
    """No permite filas duplicadas en el manifiesto."""
    reports_dir = tmp_path / "reports"
    _write_report(reports_dir, _make_report(run_id="run_dup_1"))

    manifest_path = tmp_path / "manifest.yaml"
    _write_manifest(
        manifest_path,
        {
            "notas": [],
            "filas": [
                {"nivel": "A", "fila": "A2", "etiqueta": "Uno", "run_id": "run_dup_1", "nota": ""},
                {"nivel": "A", "fila": "A2", "etiqueta": "Dos", "run_id": "run_dup_1", "nota": ""},
            ],
        },
    )

    with pytest.raises(AblationError, match="A2"):
        generate_ablation_markdown(manifest_path=manifest_path, reports_dir=reports_dir)


def test_ablation_rejects_mismatched_judge_in_level_b(tmp_path: Path) -> None:
    """En Nivel B, todas las filas con run_id deben compartir el mismo juez."""
    reports_dir = tmp_path / "reports"
    _write_report(
        reports_dir,
        _make_report(
            run_id="run_b1", judge_provider="anthropic", judge_llm_model="claude-haiku-5-5"
        ),
    )
    _write_report(
        reports_dir,
        _make_report(run_id="run_b2", judge_provider="google", judge_llm_model="gemini-3.8-flash"),
    )

    manifest_path = tmp_path / "manifest.yaml"
    _write_manifest(
        manifest_path,
        {
            "notas": [],
            "filas": [
                {"nivel": "B", "fila": "B1", "etiqueta": "Juez 1", "run_id": "run_b1", "nota": ""},
                {"nivel": "B", "fila": "B2", "etiqueta": "Juez 2", "run_id": "run_b2", "nota": ""},
            ],
        },
    )

    with pytest.raises(AblationError, match="juez"):
        generate_ablation_markdown(manifest_path=manifest_path, reports_dir=reports_dir)


@pytest.mark.parametrize(
    ("override_kwargs", "expected_match"),
    [
        ({"split": EvalSplit.CALIBRATION}, "split"),
        ({"dataset_version": "v2"}, "dataset_version"),
        ({"llm_model": "llama-3.3-70b-versatile"}, "generador"),
    ],
)
def test_ablation_rejects_mismatched_split_dataset_or_generator_in_level_b(
    tmp_path: Path,
    override_kwargs: dict[str, object],
    expected_match: str,
) -> None:
    """En Nivel B, todas las filas deben compartir split, dataset_version y generador."""
    reports_dir = tmp_path / "reports"
    _write_report(reports_dir, _make_report(run_id="run_b_base"))
    _write_report(reports_dir, _make_report(run_id="run_b_other", **override_kwargs))  # type: ignore[arg-type]

    manifest_path = tmp_path / "manifest.yaml"
    _write_manifest(
        manifest_path,
        {
            "notas": [],
            "filas": [
                {
                    "nivel": "B",
                    "fila": "B1",
                    "etiqueta": "Base",
                    "run_id": "run_b_base",
                    "nota": "",
                },
                {
                    "nivel": "B",
                    "fila": "B2",
                    "etiqueta": "Diferente",
                    "run_id": "run_b_other",
                    "nota": "",
                },
            ],
        },
    )

    with pytest.raises(AblationError, match=expected_match):
        generate_ablation_markdown(manifest_path=manifest_path, reports_dir=reports_dir)
