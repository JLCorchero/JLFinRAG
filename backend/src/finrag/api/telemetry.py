"""Configuración del provider OpenTelemetry, opcionalmente conectado a Phoenix."""

import os

from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
from opentelemetry.trace import TracerProvider


def build_tracer_provider() -> TracerProvider:
    """Crea un provider Phoenix si hay colector, o uno local sin exportador.

    No se registra ningún provider global. En despliegues sin colector, las
    trazas se descartan de forma local para conservar la misma instrumentación.
    """
    endpoint = os.getenv("PHOENIX_COLLECTOR_ENDPOINT", "").strip()
    if not endpoint:
        return SDKTracerProvider()

    from phoenix.otel import register

    return register(
        project_name="finrag",
        endpoint=endpoint,
        batch=True,
        set_global_tracer_provider=False,
        auto_instrument=False,
    )
