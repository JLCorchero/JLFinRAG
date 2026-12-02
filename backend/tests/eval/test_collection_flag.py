"""Tests SDD/TDD para el parámetro --collection en eval.run y eval.calibrate (CA6, T4.6)."""

from __future__ import annotations

from eval.calibrate import build_arg_parser as build_calibrate_parser
from eval.config import EvalRunConfig
from eval.run import build_parser as build_run_parser


def test_ca6_eval_run_acepta_collection() -> None:
    """CA6: eval.run expone --collection en CLI y EvalRunConfig.collection."""
    assert "collection" in EvalRunConfig.model_fields
    parser = build_run_parser()
    option_strings = {opt for action in parser._actions for opt in action.option_strings}
    assert "--collection" in option_strings


def test_ca6_eval_calibrate_acepta_collection() -> None:
    """CA6: eval.calibrate expone --collection en CLI."""
    parser = build_calibrate_parser()
    option_strings = {opt for action in parser._actions for opt in action.option_strings}
    assert "--collection" in option_strings
