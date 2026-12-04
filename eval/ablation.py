"""Generador determinista de ABLATION.md a partir de un manifiesto YAML y EvalReports."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import ValidationError

from finrag.contracts.eval import EvalReport, MetricCI


class AblationError(ValueError):
    """Error de validación o lectura del manifiesto/informes de ablation."""


@dataclass(frozen=True)
class _ManifestRow:
    nivel: Literal["A", "B"]
    fila: str
    etiqueta: str
    run_id: str | None
    nota: str


@dataclass(frozen=True)
class _LoadedRow:
    spec: _ManifestRow
    report: EvalReport | None


def _load_manifest(manifest_path: Path) -> tuple[list[_ManifestRow], list[str]]:
    if not manifest_path.is_file():
        raise AblationError(f"No existe el manifiesto: {manifest_path}")
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise AblationError(f"YAML inválido en {manifest_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise AblationError("El manifiesto debe ser un mapeo YAML con 'filas' y 'notas'.")

    raw_filas = raw.get("filas")
    if not isinstance(raw_filas, list):
        raise AblationError("El manifiesto debe incluir una lista 'filas'.")

    raw_notas = raw.get("notas", [])
    if raw_notas is None:
        raw_notas = []
    if not isinstance(raw_notas, list) or not all(isinstance(n, str) for n in raw_notas):
        raise AblationError("El campo 'notas' del manifiesto debe ser una lista de strings.")

    seen_filas: set[str] = set()
    rows: list[_ManifestRow] = []
    for idx, item in enumerate(raw_filas):
        if not isinstance(item, dict):
            raise AblationError(f"Entrada #{idx} de 'filas' debe ser un mapeo.")
        nivel = str(item.get("nivel", "")).strip().upper()
        if nivel not in {"A", "B"}:
            raise AblationError(
                f"Nivel inválido en entrada #{idx}: {nivel!r} (esperado 'A' o 'B')."
            )
        fila = str(item.get("fila", "")).strip()
        if not fila:
            raise AblationError(f"Falta 'fila' no vacía en entrada #{idx}.")
        if fila in seen_filas:
            raise AblationError(f"Fila duplicada en el manifiesto: '{fila}'.")
        seen_filas.add(fila)

        etiqueta = str(item.get("etiqueta", "")).strip()
        raw_run_id = item.get("run_id")
        run_id = str(raw_run_id).strip() if raw_run_id is not None else None
        if run_id == "":
            run_id = None
        nota = str(item.get("nota") or "").strip()

        rows.append(
            _ManifestRow(
                nivel="A" if nivel == "A" else "B",
                fila=fila,
                etiqueta=etiqueta,
                run_id=run_id,
                nota=nota,
            )
        )

    return rows, list(raw_notas)


def _load_report(reports_dir: Path, row: _ManifestRow) -> EvalReport | None:
    if row.run_id is None:
        return None
    report_path = reports_dir / f"{row.run_id}.json"
    if not report_path.is_file():
        raise AblationError(
            f"Fila '{row.fila}': no se encontró el informe final '{report_path}' "
            f"para run_id='{row.run_id}'."
        )
    try:
        return EvalReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        raise AblationError(
            f"Fila '{row.fila}': informe inválido en '{report_path}': {exc}"
        ) from exc


def _validate_level_b_homogeneity(loaded_b: Sequence[_LoadedRow]) -> None:
    completed = [item for item in loaded_b if item.report is not None]
    if len(completed) < 2:
        return

    ref_spec = completed[0].spec
    ref = completed[0].report
    assert ref is not None

    ref_gen = (ref.generator_provider, ref.llm_model)
    ref_judge: tuple[str | None, str | None] | None = None
    ref_judge_fila: str | None = None
    if ref.judge_provider is not None or ref.judge_llm_model is not None:
        ref_judge = (ref.judge_provider, ref.judge_llm_model)
        ref_judge_fila = ref_spec.fila

    for item in completed[1:]:
        rep = item.report
        assert rep is not None
        if rep.split != ref.split:
            raise AblationError(
                f"Inconsistencia en Nivel B entre '{ref_spec.fila}' y '{item.spec.fila}': "
                f"split distinto ({ref.split.value!r} vs {rep.split.value!r})."
            )
        if rep.dataset_version != ref.dataset_version:
            raise AblationError(
                f"Inconsistencia en Nivel B entre '{ref_spec.fila}' y '{item.spec.fila}': "
                f"dataset_version distinto ({ref.dataset_version!r} vs {rep.dataset_version!r})."
            )
        cur_gen = (rep.generator_provider, rep.llm_model)
        if cur_gen != ref_gen:
            raise AblationError(
                f"Inconsistencia en Nivel B entre '{ref_spec.fila}' y '{item.spec.fila}': "
                f"generador distinto ({ref_gen!r} vs {cur_gen!r})."
            )
        if rep.judge_provider is not None or rep.judge_llm_model is not None:
            cur_judge = (rep.judge_provider, rep.judge_llm_model)
            if ref_judge is None:
                ref_judge = cur_judge
                ref_judge_fila = item.spec.fila
            elif cur_judge != ref_judge:
                raise AblationError(
                    f"Inconsistencia en Nivel B entre '{ref_judge_fila}' y '{item.spec.fila}': "
                    f"juez distinto ({ref_judge!r} vs {cur_judge!r})."
                )


def _fmt_ratio(value: float | None, ci: MetricCI | None = None) -> str:
    if value is None:
        return "—"
    base = f"{value:.4f}"
    if ci is not None:
        return f"{base} [{ci.low:.4f}, {ci.high:.4f}]"
    return base


def _fmt_ms(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}"


def _fmt_pair(provider: str | None, model: str | None) -> str:
    if not provider and not model:
        return "—"
    if provider and model:
        return f"`{provider}:{model}`"
    return f"`{provider or model}`"


def _fmt_failures(failures: Sequence[str]) -> str:
    if not failures:
        return "—"
    return f"{len(failures)} ({', '.join(failures)})"


def _fmt_cell_text(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip() or "—"


def _md_row(cells: Sequence[str]) -> str:
    return f"| {' | '.join(cells)} |"


def _render_level_a(rows: Sequence[_LoadedRow]) -> list[str]:
    headers = [
        "Fila",
        "Etiqueta",
        "run_id",
        "Modo",
        "Reranker / Backend",
        "τ",
        "Generador",
        "Juez",
        "git_sha",
        "Recall@5 [IC95]",
        "MRR",
        "NDCG@5",
        "Abstention F1 [IC95]",
        "P50 (ms)",
        "P95 (ms)",
        "Nota",
    ]
    aligns = [
        ":---",
        ":---",
        ":---",
        ":---",
        ":---",
        ":---:",
        ":---",
        ":---",
        ":---",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---",
    ]
    lines = ["## Nivel A", "", _md_row(headers), _md_row(aligns)]
    for item in rows:
        spec = item.spec
        rep = item.report
        nota_cell = _fmt_cell_text(spec.nota)
        if rep is None:
            cells = [f"`{spec.fila}`", _fmt_cell_text(spec.etiqueta), "pendiente"]
            cells.extend(["—"] * 12)
            cells.append(nota_cell)
            lines.append(_md_row(cells))
            continue

        cis = rep.confidence_intervals
        recall_str = _fmt_ratio(rep.retrieval.recall_at_5, cis.get("recall_at_5"))
        mrr_str = _fmt_ratio(rep.retrieval.mrr)
        ndcg_str = _fmt_ratio(rep.retrieval.ndcg_at_5)
        abs_f1_str = _fmt_ratio(
            rep.abstention.f1 if rep.abstention is not None else None,
            cis.get("abstention_f1"),
        )
        tau_str = f"{rep.tau:.4f}" if rep.tau is not None else "—"
        reranker_str = f"`{rep.reranker_model}`" if rep.reranker_model else "—"
        gen_str = _fmt_pair(rep.generator_provider, rep.llm_model)
        judge_str = _fmt_pair(rep.judge_provider, rep.judge_llm_model)
        sha_str = f"`{rep.git_sha}`" if rep.git_sha else "—"

        lines.append(
            _md_row(
                [
                    f"`{spec.fila}`",
                    _fmt_cell_text(spec.etiqueta),
                    f"`{rep.run_id}`",
                    f"`{rep.mode.value}`",
                    reranker_str,
                    tau_str,
                    gen_str,
                    judge_str,
                    sha_str,
                    recall_str,
                    mrr_str,
                    ndcg_str,
                    abs_f1_str,
                    _fmt_ms(rep.latency.p50_ms),
                    _fmt_ms(rep.latency.p95_ms),
                    nota_cell,
                ]
            )
        )
    return lines


def _render_level_b(rows: Sequence[_LoadedRow]) -> list[str]:
    headers = [
        "Fila",
        "Etiqueta",
        "run_id",
        "Modo",
        "Reranker / Backend",
        "τ",
        "Generador",
        "Juez",
        "git_sha",
        "Recall@5",
        "Citation Prec.",
        "Citation Rec.",
        "Abstention F1",
        "Faithfulness",
        "Answer Rel.",
        "P50 (ms)",
        "P95 (ms)",
        "det_gen_failures",
        "Nota",
    ]
    aligns = [
        ":---",
        ":---",
        ":---",
        ":---",
        ":---",
        ":---:",
        ":---",
        ":---",
        ":---",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---:",
        ":---",
        ":---",
    ]
    lines = ["## Nivel B", "", _md_row(headers), _md_row(aligns)]
    for item in rows:
        spec = item.spec
        rep = item.report
        nota_cell = _fmt_cell_text(spec.nota)
        if rep is None:
            cells = [f"`{spec.fila}`", _fmt_cell_text(spec.etiqueta), "pendiente"]
            cells.extend(["—"] * 15)
            cells.append(nota_cell)
            lines.append(_md_row(cells))
            continue

        gen = rep.generation
        tau_str = f"{rep.tau:.4f}" if rep.tau is not None else "—"
        reranker_str = f"`{rep.reranker_model}`" if rep.reranker_model else "—"
        gen_str = _fmt_pair(rep.generator_provider, rep.llm_model)
        judge_str = _fmt_pair(rep.judge_provider, rep.judge_llm_model)
        sha_str = f"`{rep.git_sha}`" if rep.git_sha else "—"

        lines.append(
            _md_row(
                [
                    f"`{spec.fila}`",
                    _fmt_cell_text(spec.etiqueta),
                    f"`{rep.run_id}`",
                    f"`{rep.mode.value}`",
                    reranker_str,
                    tau_str,
                    gen_str,
                    judge_str,
                    sha_str,
                    _fmt_ratio(rep.retrieval.recall_at_5),
                    _fmt_ratio(gen.citation_precision if gen else None),
                    _fmt_ratio(gen.citation_recall if gen else None),
                    _fmt_ratio(rep.abstention.f1 if rep.abstention else None),
                    _fmt_ratio(gen.faithfulness if gen else None),
                    _fmt_ratio(gen.answer_relevancy if gen else None),
                    _fmt_ms(rep.latency.p50_ms),
                    _fmt_ms(rep.latency.p95_ms),
                    _fmt_failures(rep.deterministic_generation_failures),
                    nota_cell,
                ]
            )
        )
    return lines


def generate_ablation_markdown(
    *,
    manifest_path: Path,
    reports_dir: Path = Path("eval/reports"),
) -> str:
    """Genera el contenido Markdown determinista de ABLATION.md."""
    manifest_rows, notas = _load_manifest(manifest_path)
    loaded = [_LoadedRow(spec=row, report=_load_report(reports_dir, row)) for row in manifest_rows]

    rows_a = [item for item in loaded if item.spec.nivel == "A"]
    rows_b = [item for item in loaded if item.spec.nivel == "B"]
    _validate_level_b_homogeneity(rows_b)

    sections: list[str] = ["# Ablation Study — FinRAG", ""]
    sections.extend(_render_level_a(rows_a))
    sections.append("")
    sections.extend(_render_level_b(rows_b))
    sections.append("")
    sections.append("## Notas metodológicas")
    sections.append("")
    if notas:
        sections.extend(f"- {nota}" for nota in notas)
    else:
        sections.append("—")
    sections.append("")

    return "\n".join(sections)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Genera ABLATION.md de forma determinista.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("eval/config/ablation_manifest.yaml"),
        help="Ruta al manifiesto YAML de ablation.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("eval/reports/ABLATION.md"),
        help="Ruta de salida del archivo ABLATION.md.",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=Path("eval/reports"),
        help="Directorio raíz de informes EvalReport finales (JSON).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada CLI."""
    args = _parse_args(argv)
    markdown = generate_ablation_markdown(
        manifest_path=args.manifest,
        reports_dir=args.reports_dir,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(markdown, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
