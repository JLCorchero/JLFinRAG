"""Tests de resolución de git_sha en informes de evaluación y objetivos del Makefile."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from eval import run as eval_run

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_resolve_git_sha_prefers_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si GIT_SHA está definida en el entorno, se prioriza sobre git rev-parse."""
    monkeypatch.setenv("GIT_SHA", "deadbeef")

    def _fail_run(*args: object, **kwargs: object) -> object:
        raise AssertionError("No debe invocar git cuando GIT_SHA ya está definida")

    monkeypatch.setattr(eval_run.subprocess, "run", _fail_run)
    assert eval_run._resolve_git_sha() == "deadbeef"


def test_resolve_git_sha_ignores_blank_env_and_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Una variable GIT_SHA vacía o con espacios recurre al fallback de git."""
    monkeypatch.setenv("GIT_SHA", "   ")

    class _Proc:
        returncode = 0
        stdout = "cafebabe\n"

    monkeypatch.setattr(eval_run.subprocess, "run", lambda *a, **kw: _Proc())
    assert eval_run._resolve_git_sha() == "cafebabe"


def test_resolve_git_sha_without_env_and_without_git_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sin GIT_SHA y sin binario git disponible, devuelve None sin fallar."""
    monkeypatch.delenv("GIT_SHA", raising=False)

    def _no_git(*args: object, **kwargs: object) -> object:
        raise FileNotFoundError("git no instalado")

    monkeypatch.setattr(eval_run.subprocess, "run", _no_git)
    assert eval_run._resolve_git_sha() is None


def test_resolve_git_sha_without_env_and_git_error_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si git rev-parse falla (p. ej. fuera de un repo), devuelve None."""
    monkeypatch.delenv("GIT_SHA", raising=False)

    def _subproc_error(*args: object, **kwargs: object) -> object:
        raise subprocess.SubprocessError("git error")

    monkeypatch.setattr(eval_run.subprocess, "run", _subproc_error)
    assert eval_run._resolve_git_sha() is None


def test_makefile_passes_git_sha_and_defines_ablation() -> None:
    """El Makefile pasa GIT_SHA en el objetivo eval y define el objetivo ablation."""
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    assert "eval:" in makefile
    assert "GIT_SHA=" in makefile
    assert "ablation:" in makefile
    assert "eval.ablation" in makefile
