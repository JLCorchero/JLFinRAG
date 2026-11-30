"""Módulo de ingesta del corpus normativo de FinRAG."""

from __future__ import annotations

from typing import Any

__all__ = [
    "DEFAULT_CATALOG_PATH",
    "DEFAULT_LOCK_PATH",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_RAW_DIR",
    "USER_AGENT",
    "AntiBotBlockedError",
    "DocumentVerificationError",
    "DownloadError",
    "IdentifierVerification",
    "LockEntry",
    "LockVerificationError",
    "ManifestEntry",
    "ManifestLock",
    "RawManifest",
    "VersionType",
    "download_corpus",
    "download_document",
    "load_catalog",
    "raw_document_path",
    "verify_document_identifiers",
]

_CATALOG_EXPORTS = {"DEFAULT_CATALOG_PATH", "load_catalog", "raw_document_path"}


def __getattr__(name: str) -> Any:
    """Importación diferida para evitar ``RuntimeWarning`` al ejecutar submódulos con ``-m``."""
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    if name in _CATALOG_EXPORTS:
        from finrag.ingest import catalog

        return getattr(catalog, name)
    from finrag.ingest import download

    return getattr(download, name)
