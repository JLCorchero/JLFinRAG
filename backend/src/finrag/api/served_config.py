"""Lectura de configuración de recuperación usada por el servicio."""

from __future__ import annotations

from pathlib import Path


def load_served_tau(tau_path: Path, reranker_model: str, reranker_backend: str) -> float:
    """Obtiene el umbral calibrado para el modelo y backend servidos."""
    raise NotImplementedError("La lectura del umbral servido se implementará en T5.2")
