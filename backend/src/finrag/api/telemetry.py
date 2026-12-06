"""Configuración de telemetría Phoenix para la API (stub de T5.3, Entrega 1)."""

from opentelemetry.trace import TracerProvider


def build_tracer_provider() -> TracerProvider:
    """Construye el provider Phoenix o un provider local sin exportador."""
    raise NotImplementedError("La configuración de telemetría se implementa en la entrega 2")
