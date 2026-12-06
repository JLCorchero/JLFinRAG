"""Control de regresiones sin LLM: coherencia de la configuración de evaluación (T5.0).

Comprueba, sin red ni modelos, que:
- ``tau.json["default"]`` existe en ``tau.json["rerankers"]`` y coincide con los
  defaults servidos de reranker (modelo y backend);
- cada ``run_id`` del manifiesto (no nulo) tiene ``reports_dir/<run_id>.json``
  válido como ``EvalReport`` (los informes de ``runs/`` no son FINAL);
- ``fila`` es única en el manifiesto y ``etiqueta`` es única dentro de cada ``nivel``.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from finrag.contracts.eval import EvalReport


def check_config_consistency(
    *,
    tau_path: Path,
    manifest_path: Path,
    reports_dir: Path,
    default_reranker_model: str,
    default_reranker_backend: str,
) -> list[str]:
    """Devuelve la lista de problemas encontrados (vacía si todo es coherente).

    Los errores de E/S o de sintaxis en ``tau.json`` o en el manifiesto se propagan
    tal cual: son fallos del entorno, no incoherencias de configuración.
    """
    problemas: list[str] = []
    problemas += _check_tau_default(tau_path, default_reranker_model, default_reranker_backend)

    filas = _load_filas(manifest_path)
    problemas += _check_run_reports(filas, reports_dir)
    problemas += _check_unicidad(filas)
    return problemas


def _check_tau_default(tau_path: Path, modelo: str, backend: str) -> list[str]:
    """CA1: la entrada ``default`` de tau.json debe existir y coincidir con el servido."""
    tau = json.loads(tau_path.read_text(encoding="utf-8"))
    default_key = tau.get("default")
    rerankers: dict[str, Any] = tau.get("rerankers") or {}

    if default_key not in rerankers:
        return [f"tau.json: la entrada default '{default_key}' no existe en rerankers"]

    entrada = rerankers[default_key]
    problemas: list[str] = []
    if entrada.get("reranker_model") != modelo:
        problemas.append(
            f"tau.json: la entrada default '{default_key}' tiene reranker_model="
            f"'{entrada.get('reranker_model')}', pero el servido es '{modelo}'"
        )
    if entrada.get("reranker_backend") != backend:
        problemas.append(
            f"tau.json: la entrada default '{default_key}' tiene reranker_backend="
            f"'{entrada.get('reranker_backend')}', pero el servido es '{backend}'"
        )
    return problemas


def _load_filas(manifest_path: Path) -> list[dict[str, Any]]:
    """Lee la lista ``filas`` del manifiesto YAML (vacía si no existe la clave)."""
    manifiesto = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    return list(manifiesto.get("filas") or [])


def _check_run_reports(filas: list[dict[str, Any]], reports_dir: Path) -> list[str]:
    """CA2: cada ``run_id`` no nulo tiene un informe FINAL válido en ``reports_dir``."""
    problemas: list[str] = []
    for fila in filas:
        run_id = fila.get("run_id")
        if run_id is None:
            # run_id nulo: lo trata T5.1, no es un problema de este control.
            continue
        ruta = reports_dir / f"{run_id}.json"
        if not ruta.is_file():
            problemas.append(
                f"fila {fila.get('fila')}: no existe el informe FINAL '{ruta.name}' "
                f"(run_id '{run_id}') en {reports_dir}"
            )
            continue
        try:
            EvalReport.model_validate_json(ruta.read_text(encoding="utf-8"))
        except ValidationError:
            problemas.append(
                f"fila {fila.get('fila')}: el informe '{run_id}' no es un EvalReport válido"
            )
    return problemas


def _check_unicidad(filas: list[dict[str, Any]]) -> list[str]:
    """CA3: ``fila`` única en todo el manifiesto y ``etiqueta`` única dentro de cada ``nivel``."""
    problemas: list[str] = []

    filas_repetidas = Counter(fila.get("fila") for fila in filas)
    for valor, veces in filas_repetidas.items():
        if veces > 1:
            problemas.append(f"fila duplicada '{valor}' ({veces} veces) en el manifiesto")

    etiquetas_por_nivel: Counter[tuple[Any, Any]] = Counter(
        (fila.get("nivel"), fila.get("etiqueta")) for fila in filas
    )
    for (nivel, etiqueta), veces in etiquetas_por_nivel.items():
        if veces > 1:
            problemas.append(f"etiqueta duplicada '{etiqueta}' en el nivel {nivel} ({veces} veces)")
    return problemas
