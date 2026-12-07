"""Configuración y tipos del límite de consultas de la demo."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from math import ceil
from threading import Lock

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
    """Límite en memoria por IP y día UTC, seguro frente a llamadas concurrentes."""

    _WINDOW = timedelta(seconds=60)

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
        self._lock = Lock()
        self._requests: dict[str, deque[datetime]] = {}
        self._day: date | None = None
        self._daily_count = 0

    def check(self, ip: str) -> RateDecision:
        """Comprueba y, si procede, consume un cupo."""
        with self._lock:
            now = self._as_utc(self.clock())
            today = now.date()
            if self._day != today:
                self._day = today
                self._daily_count = 0

            cutoff = now - self._WINDOW
            self._prune(cutoff)
            # El tope diario va primero: si está agotado, el reintento útil es tras medianoche UTC.
            if self._daily_count >= self.per_day:
                midnight = datetime.combine(today + timedelta(days=1), time.min, tzinfo=UTC)
                retry_after_s = max(1, ceil((midnight - now).total_seconds()))
                return RateDecision(allowed=False, retry_after_s=retry_after_s)

            marks = self._requests.get(ip)
            if marks is not None and len(marks) >= self.per_minute:
                retry_after_s = max(1, ceil((marks[0] + self._WINDOW - now).total_seconds()))
                return RateDecision(allowed=False, retry_after_s=retry_after_s)

            if marks is None:
                if len(self._requests) >= self.max_ips:
                    oldest_ip = min(
                        self._requests,
                        key=lambda tracked_ip: self._requests[tracked_ip][-1],
                    )
                    del self._requests[oldest_ip]
                marks = deque()
                self._requests[ip] = marks

            marks.append(now)
            self._daily_count += 1
            return RateDecision(allowed=True, retry_after_s=0)

    def tracked_ips(self) -> int:
        """Devuelve el número de IPs presentes en el registro en memoria."""
        with self._lock:
            now = self._as_utc(self.clock())
            self._prune(now - self._WINDOW)
            return len(self._requests)

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        """Normaliza el reloj al huso UTC, tratando los valores ingenuos como UTC."""
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def _prune(self, cutoff: datetime) -> None:
        """Elimina marcas expiradas y direcciones que ya no tienen marcas vigentes."""
        expired_ips = []
        for tracked_ip, marks in self._requests.items():
            while marks and marks[0] <= cutoff:
                marks.popleft()
            if not marks:
                expired_ips.append(tracked_ip)
        for tracked_ip in expired_ips:
            del self._requests[tracked_ip]


def client_ip(request: Request, trusted_proxies: int) -> str:
    """Obtiene la IP del cliente según la profundidad de proxies confiables."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if trusted_proxies > 0 and forwarded_for:
        addresses = [address.strip() for address in forwarded_for.split(",") if address.strip()]
        if addresses:
            if len(addresses) >= trusted_proxies:
                return addresses[-trusted_proxies]
            return addresses[0]

    return request.client.host if request.client is not None else "unknown"
