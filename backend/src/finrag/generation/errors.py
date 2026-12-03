"""Errores tipados para los proveedores LLM de FinRAG."""

from __future__ import annotations

from enum import StrEnum


class ErrorKind(StrEnum):
    """Clasificación de fallos de proveedor según la política de fallback (D3)."""

    RETRYABLE = "retryable"
    NON_RETRYABLE = "non_retryable"
    INVALID_JSON = "invalid_json"
    TIMEOUT = "timeout"


class ProviderError(Exception):
    """Error normalizado de un proveedor LLM sin exponer secretos ni cabeceras."""

    def __init__(
        self,
        kind: ErrorKind,
        status: int | None = None,
        message: str = "Error de proveedor LLM",
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.message = message
