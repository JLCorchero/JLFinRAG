"""Control de regresiones sin LLM: coherencia de la configuración de evaluación (T5.0).

STUB de la Entrega 1 (tests en rojo). La implementación real llega en la Entrega 2.
"""

from __future__ import annotations

from pathlib import Path


def check_config_consistency(
    *,
    tau_path: Path,
    manifest_path: Path,
    reports_dir: Path,
    default_reranker_model: str,
    default_reranker_backend: str,
) -> list[str]:
    """Devuelve la lista de problemas encontrados (vacía si todo es coherente)."""
    return ["NO IMPLEMENTADO"]
