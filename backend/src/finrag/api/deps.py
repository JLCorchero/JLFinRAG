"""Tipos de dependencias de la API."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from finrag.contracts.api import HealthResponse


class HealthProbe(Protocol):
    """Probe que devuelve el estado consolidado del servicio."""

    def check(self) -> HealthResponse:
        """Comprueba la salud de las dependencias."""
        ...


@dataclass(frozen=True)
class ApiDeps:
    """Dependencias inyectables de los endpoints de la API."""

    health: HealthProbe
    manifest_path: Path
    reports_dir: Path
