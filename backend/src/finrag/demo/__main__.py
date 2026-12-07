"""Punto de entrada ``python -m finrag.demo`` para grabar la demo estática (T6.1)."""

from __future__ import annotations

import argparse
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from finrag.api.eval_summary import load_ablation_rows
from finrag.api.factory import build_production_deps
from finrag.api.served_config import load_served_tau
from finrag.demo.record import (
    build_demo_config,
    load_prompts,
    record_demo,
    write_demo,
)
from finrag.generation.config import GenerationSettings
from finrag.retrieval.config import RetrievalSettings

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROMPTS = Path("frontend/src/demo/prompts.json")
DEFAULT_OUT_DIR = Path("frontend/src/demo")


def _git_sha(repo_root: Path) -> str:
    """Devuelve ``GIT_SHA`` si está definida; si no, el SHA corto de ``HEAD``."""
    from_env = os.environ.get("GIT_SHA", "").strip()
    if from_env:
        return from_env
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def main(argv: Sequence[str] | None = None) -> int:
    """Graba ``responses.json`` y ``eval_summary.json`` con el motor real."""
    parser = argparse.ArgumentParser(description="Graba la demo estática de FinRAG.")
    parser.add_argument("--prompts", type=Path, default=DEFAULT_PROMPTS)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    prompts_path = args.prompts if args.prompts.is_absolute() else REPO_ROOT / args.prompts
    out_dir = args.out_dir if args.out_dir.is_absolute() else REPO_ROOT / args.out_dir

    prompts = load_prompts(prompts_path)
    retrieval_settings = RetrievalSettings()
    generation_settings = GenerationSettings()
    tau = load_served_tau(
        REPO_ROOT / "eval/config/tau.json",
        retrieval_settings.reranker_model,
        retrieval_settings.reranker_backend,
    )
    config = build_demo_config(retrieval_settings, generation_settings, tau)
    git_sha = _git_sha(REPO_ROOT)

    deps, close = build_production_deps(REPO_ROOT)
    try:
        recording = record_demo(
            deps.engine,
            prompts,
            config=config,
            git_sha=git_sha,
            now=lambda: datetime.now(UTC),
        )
        rows = load_ablation_rows(deps.manifest_path, deps.reports_dir)
        write_demo(recording, rows, out_dir)
    finally:
        close()

    print(f"Demo grabada en {out_dir} ({len(recording.responses)} respuestas, sha {git_sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
