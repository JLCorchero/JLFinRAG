"""Configuración y tipos del límite de consultas de la demo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fastapi import Request
from pydantic import Field
from pydantic_settings import BaseSettings


class RateLimitSettings(BaseSettings):
    """Configuración del límite, leída de variables de entorno sin archivo local."""

    rate_limit_per_minute: int = Field(default=4, ge=1)
    rate_limit_per_day: int = Field(default=150, ge=1)
    rate_limit_trusted_proxies: int = Field(default=1, ge=0)
    rate_limit_max_ips: int = Field(default=10_000, ge=1)


@dataclass(frozen=True)
class RateDecision:
    """Decisión de autorización y demora mínima antes del siguiente intento."""

    allowed: bool
    retry_after_s: int


class RateLimiter:
    """Límite en memoria; la lógica se implementa en la Entrega 2."""

    def __init__(
        self,
        per_minute: int,
        per_day: int,
        max_ips: int,
        clock: Callable[[], datetime],
    ) -> None:
        self.per_minute = per_minute
        self.per_day = per_day
        self.max_ips = max_ips
        self.clock = clock

    def check(self, ip: str) -> RateDecision:
        """Comprueba y, si procede, consume un cupo."""
        raise NotImplementedError

    def tracked_ips(self) -> int:
        """Devuelve el número de IPs presentes en el registro en memoria."""
        raise NotImplementedError


def client_ip(request: Request, trusted_proxies: int) -> str:
    """Obtiene la IP del cliente según la profundidad de proxies confiables."""
    raise NotImplementedError
