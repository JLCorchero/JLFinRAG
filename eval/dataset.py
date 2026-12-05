"""Cargador y validaciones del dataset dorado de evaluación (Fase 4, T4.1)."""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from finrag.contracts.eval import EvalCase, EvalCategory, EvalSplit

DEFAULT_MANIFEST_PATH = Path("docs/corpus/manifest.lock.json")

EXPECTED_TOTAL_CASES = 80
EXPECTED_SPLIT_COUNTS: dict[EvalSplit, int] = {
    EvalSplit.CALIBRATION: 24,
    EvalSplit.TEST: 56,
}
EXPECTED_CATEGORY_COUNTS: dict[EvalCategory, int] = {
    EvalCategory.LOOKUP: 32,
    EvalCategory.MULTI_NORMA: 20,
    EvalCategory.OUT_OF_CORPUS: 16,
    EvalCategory.ADVERSARIAL: 12,
}
EXPECTED_STRATIFIED_COUNTS: dict[EvalSplit, dict[EvalCategory, int]] = {
    EvalSplit.CALIBRATION: {
        EvalCategory.LOOKUP: 10,
        EvalCategory.MULTI_NORMA: 6,
        EvalCategory.OUT_OF_CORPUS: 5,
        EvalCategory.ADVERSARIAL: 3,
    },
    EvalSplit.TEST: {
        EvalCategory.LOOKUP: 22,
        EvalCategory.MULTI_NORMA: 14,
        EvalCategory.OUT_OF_CORPUS: 11,
        EvalCategory.ADVERSARIAL: 9,
    },
}


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"no existe el fichero requerido: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_version(
    dataset_path: str | Path,
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
) -> str:
    """Calcula ``sha256(jsonl) + sha256(manifest.lock.json)[:12]``."""
    jsonl_sha = _sha256_file(Path(dataset_path))
    manifest_sha = _sha256_file(Path(manifest_path))
    return f"{jsonl_sha}{manifest_sha[:12]}"


def validate_dataset_cases(
    cases: Sequence[EvalCase], *, validate_distribution: bool = True
) -> None:
    """Valida unicidad de IDs y, opcionalmente, split 24/56, mezcla y estratificación."""
    if not cases:
        raise ValueError("el dataset no puede estar vacío")

    id_counts = Counter(case.case_id for case in cases)
    duplicates = sorted(cid for cid, count in id_counts.items() if count > 1)
    if duplicates:
        raise ValueError(f"case_id duplicados en el dataset: {', '.join(duplicates)}")

    if not validate_distribution:
        return

    if len(cases) != EXPECTED_TOTAL_CASES:
        raise ValueError(
            f"el dataset debe tener exactamente {EXPECTED_TOTAL_CASES} casos; tiene {len(cases)}"
        )

    split_counts = Counter(case.split for case in cases)
    for split, expected in EXPECTED_SPLIT_COUNTS.items():
        actual = split_counts.get(split, 0)
        if actual != expected:
            raise ValueError(f"split '{split.value}' debe tener {expected} casos; tiene {actual}")

    category_counts = Counter(case.category for case in cases)
    for category, expected in EXPECTED_CATEGORY_COUNTS.items():
        actual = category_counts.get(category, 0)
        if actual != expected:
            raise ValueError(
                f"categoría '{category.value}' debe tener {expected} casos; tiene {actual}"
            )

    strat_counts = Counter((case.split, case.category) for case in cases)
    for split, cat_map in EXPECTED_STRATIFIED_COUNTS.items():
        for category, expected in cat_map.items():
            actual = strat_counts.get((split, category), 0)
            if actual != expected:
                raise ValueError(
                    f"estratificación inválida para ({split.value}, {category.value}): "
                    f"esperado {expected}, obtenido {actual}"
                )


def load_dataset(
    path: str | Path,
    *,
    validate_distribution: bool = True,
) -> list[EvalCase]:
    """Carga y valida un dataset dorado JSONL contra ``EvalCase`` y las reglas de T4.1."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"no existe el fichero de dataset: {file_path}")

    cases: list[EvalCase] = []
    with file_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                cases.append(EvalCase.model_validate_json(stripped))
            except Exception as exc:
                raise ValueError(f"error validando línea {line_no} de {file_path}: {exc}") from exc

    validate_dataset_cases(cases, validate_distribution=validate_distribution)
    return cases
