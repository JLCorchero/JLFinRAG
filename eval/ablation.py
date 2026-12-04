"""Generador determinista de ABLATION.md a partir de un manifiesto YAML y EvalReports."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path


class AblationError(ValueError):
    """Error de validación o lectura del manifiesto/informes de ablation."""


def generate_ablation_markdown(
    *,
    manifest_path: Path,
    reports_dir: Path = Path("eval/reports"),
) -> str:
    """Genera el contenido Markdown determinista de ABLATION.md."""
    raise NotImplementedError


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada CLI."""
    raise NotImplementedError
