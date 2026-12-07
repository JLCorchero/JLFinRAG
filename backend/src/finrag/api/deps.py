"""Tipos de dependencias de la API."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from finrag.api.rate_limit import RateLimiter
from finrag.contracts.api import HealthResponse, QueryRequest
from finrag.contracts.generation import FinRAGResponse


class HealthProbe(Protocol):
    """Probe que devuelve el estado consolidado del servicio."""

    def check(self) -> HealthResponse:
        """Comprueba la salud de las dependencias."""
        ...


class QueryEngine(Protocol):
    """Interfaz del motor de consulta consumido por ``POST /api/query``."""

    def answer(self, request: QueryRequest) -> FinRAGResponse:
        """Responde a una petición validada de consulta normativa."""
        ...


class _UnavailableQueryEngine:
    """Motor provisional para conservar la compatibilidad con las deps de T5.1."""

    def answer(self, request: QueryRequest) -> FinRAGResponse:
        raise RuntimeError("El motor de consulta no está configurado")


@dataclass(frozen=True)
class ApiDeps:
    """Dependencias inyectables de los endpoints de la API."""

    health: HealthProbe
    manifest_path: Path
    reports_dir: Path
    engine: QueryEngine = field(default_factory=_UnavailableQueryEngine)
    rate_limiter: RateLimiter | None = None
    trusted_proxies: int = 1
