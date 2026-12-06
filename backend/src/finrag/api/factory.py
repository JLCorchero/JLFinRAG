"""Construcción de las dependencias de producción de la API."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from finrag.api.deps import ApiDeps


def build_production_deps(repo_root: Path) -> tuple[ApiDeps, Callable[[], None]]:
    """Construye las dependencias reales y devuelve su función de cierre."""
    raise NotImplementedError("La factoría de producción se implementará en T5.2")
