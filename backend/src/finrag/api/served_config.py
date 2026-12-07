"""Lectura de configuración de recuperación usada por el servicio."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


def load_served_tau(tau_path: Path, reranker_model: str, reranker_backend: str) -> float:
    """Obtiene el umbral calibrado para el modelo y backend servidos."""
    try:
        data: Any = json.loads(tau_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo leer la configuración de umbrales en {tau_path}") from exc

    rerankers = data.get("rerankers") if isinstance(data, dict) else None
    if not isinstance(rerankers, dict):
        raise ValueError("La configuración de tau debe contener un objeto 'rerankers'")

    matching = [
        entry
        for entry in rerankers.values()
        if isinstance(entry, dict)
        and entry.get("reranker_model") == reranker_model
        and entry.get("reranker_backend") == reranker_backend
    ]
    if not matching:
        raise ValueError(
            "No existe una entrada de tau para el modelo y backend de reranker solicitados"
        )
    if len(matching) > 1:
        raise ValueError("Hay más de una entrada de tau para el modelo y backend solicitados")

    tau = matching[0].get("tau")
    if type(tau) is not float or not math.isfinite(tau) or not 0.0 <= tau <= 1.0:
        raise ValueError("El tau configurado debe ser un float finito en el rango [0, 1]")
    return tau
