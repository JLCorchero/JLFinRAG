"""Pruebas de la configuración de umbral del servicio (T5.2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from finrag.api.served_config import load_served_tau
from finrag.retrieval.config import RetrievalSettings

REPO_ROOT = Path(__file__).resolve().parents[3]
TAU_PATH = REPO_ROOT / "eval/config/tau.json"


def _call_tau(path: Path, model: str, backend: str) -> float:
    try:
        return load_served_tau(path, model, backend)
    except NotImplementedError:
        raise AssertionError("load_served_tau todavía no está implementado") from None


def _write_tau(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(
        json.dumps({"rerankers": {str(index): row for index, row in enumerate(entries)}})
    )


def _entry(*, model: str = "model-test", backend: str = "backend-test", tau: Any = 0.4):
    return {"reranker_model": model, "reranker_backend": backend, "tau": tau}


def test_load_served_tau_devuelve_el_umbral_de_la_entrada_coincidente(tmp_path: Path) -> None:
    path = tmp_path / "tau.json"
    _write_tau(path, [_entry(model="model-otro"), _entry()])

    assert _call_tau(path, "model-test", "backend-test") == 0.4


@pytest.mark.parametrize(
    ("model", "backend"),
    [("modelo-ausente", "backend-test"), ("model-test", "backend-ausente")],
)
def test_load_served_tau_rechaza_modelo_o_backend_ausente(
    tmp_path: Path, model: str, backend: str
) -> None:
    path = tmp_path / "tau.json"
    _write_tau(path, [_entry()])

    with pytest.raises(ValueError, match=r"(?i)(entrada|coincidencia|reranker)"):
        _call_tau(path, model, backend)


def test_load_served_tau_rechaza_entradas_duplicadas(tmp_path: Path) -> None:
    path = tmp_path / "tau.json"
    _write_tau(path, [_entry(), _entry()])

    with pytest.raises(ValueError, match=r"(?i)(más de una|duplicad|coincidencia)"):
        _call_tau(path, "model-test", "backend-test")


@pytest.mark.parametrize("tau", [-0.01, 1.01, float("nan"), "0.4", None])
def test_load_served_tau_rechaza_valores_no_finitos_o_fuera_del_rango(
    tmp_path: Path, tau: Any
) -> None:
    path = tmp_path / "tau.json"
    _write_tau(path, [_entry(tau=tau)])

    with pytest.raises(ValueError, match=r"(?i)tau"):
        _call_tau(path, "model-test", "backend-test")


def test_load_served_tau_coincide_con_el_default_configurado_en_el_repo() -> None:
    settings_defaults = RetrievalSettings.model_fields
    model = settings_defaults["reranker_model"].default
    backend = settings_defaults["reranker_backend"].default
    tau_config = json.loads(TAU_PATH.read_text(encoding="utf-8"))
    expected = tau_config["rerankers"][tau_config["default"]]["tau"]

    result = _call_tau(TAU_PATH, model, backend)

    assert isinstance(result, float)
    assert 0.0 <= result <= 1.0
    assert result == expected
