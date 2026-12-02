"""Congela el dataset dorado v1 a partir de los borradores revisados (T4.3).

Selección determinista de 80 casos (32/20/16/12) entre los 96 aprobados y split
estratificado 24/56 con semilla fija. Uso:

    uv run python -m eval.freeze --out eval/datasets/golden_v1.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from eval.dataset import load_dataset
from eval.drafting import DEFAULT_DRAFTS_PATH, apply_review, load_drafts, parse_review_sheets
from finrag.contracts.eval import EvalCase, EvalCategory, EvalSplit, ExpectedBehavior

SEED = 20261202
TARGET = {
    EvalCategory.LOOKUP: 32,
    EvalCategory.MULTI_NORMA: 20,
    EvalCategory.OUT_OF_CORPUS: 16,
    EvalCategory.ADVERSARIAL: 12,
}
CALIBRATION = {
    EvalCategory.LOOKUP: 10,
    EvalCategory.MULTI_NORMA: 6,
    EvalCategory.OUT_OF_CORPUS: 5,
    EvalCategory.ADVERSARIAL: 3,
}
TRAP_ARTICLE = "BDE_CIRCULAR_2_2016:norma-8"
MIN_LOOKUP_PER_NORMA = 2


def _normas(case: EvalCase) -> frozenset[str]:
    return frozenset(g.split(":", 1)[0] for g in case.gold_article_ids)


def _select_lookup(cases: list[EvalCase], n: int, rng: random.Random) -> list[EvalCase]:
    """Recorta lookup desde las normas más representadas (mín. 2 por norma, sin tocar la trampa)."""
    keep = list(cases)
    rng.shuffle(keep)
    while len(keep) > n:
        per_norma = Counter(next(iter(_normas(c))) for c in keep)
        norma = max(per_norma, key=lambda k: (per_norma[k], k))
        if per_norma[norma] <= MIN_LOOKUP_PER_NORMA:
            raise ValueError("no se puede recortar lookup sin romper la cobertura mínima")
        victim = next(
            c
            for c in keep
            if next(iter(_normas(c))) == norma and TRAP_ARTICLE not in c.gold_article_ids
        )
        keep.remove(victim)
    return keep


def _select_multi(cases: list[EvalCase], n: int, rng: random.Random) -> list[EvalCase]:
    """Recorta los pares de normas más repetidos, conservando al menos un caso por par."""
    keep = list(cases)
    rng.shuffle(keep)
    while len(keep) > n:
        per_pair = Counter(_normas(c) for c in keep)
        pair = max(per_pair, key=lambda k: (per_pair[k], sorted(k)))
        if per_pair[pair] <= 1:
            raise ValueError("no se puede recortar multi_norma sin perder un par de normas")
        keep.remove(next(c for c in keep if _normas(c) == pair))
    return keep


def _select_adversarial(cases: list[EvalCase], n: int, rng: random.Random) -> list[EvalCase]:
    """Mantiene el equilibrio answer/abstain."""
    by_behavior: dict[ExpectedBehavior, list[EvalCase]] = defaultdict(list)
    for c in cases:
        by_behavior[c.expected_behavior].append(c)
    half = n // 2
    out: list[EvalCase] = []
    for behavior in (ExpectedBehavior.ANSWER, ExpectedBehavior.ABSTAIN):
        group = list(by_behavior[behavior])
        rng.shuffle(group)
        out.extend(group[:half])
    return out


def select_and_split(approved: list[EvalCase], seed: int = SEED) -> list[EvalCase]:
    """Selecciona 80 casos y asigna el split estratificado (24 calibration / 56 test)."""
    rng = random.Random(seed)
    by_cat: dict[EvalCategory, list[EvalCase]] = defaultdict(list)
    for c in sorted(approved, key=lambda c: c.case_id):
        by_cat[c.category].append(c)

    selected: dict[EvalCategory, list[EvalCase]] = {
        EvalCategory.LOOKUP: _select_lookup(by_cat[EvalCategory.LOOKUP], 32, rng),
        EvalCategory.MULTI_NORMA: _select_multi(by_cat[EvalCategory.MULTI_NORMA], 20, rng),
        EvalCategory.ADVERSARIAL: _select_adversarial(by_cat[EvalCategory.ADVERSARIAL], 12, rng),
    }
    ooc = list(by_cat[EvalCategory.OUT_OF_CORPUS])
    rng.shuffle(ooc)
    selected[EvalCategory.OUT_OF_CORPUS] = ooc[: TARGET[EvalCategory.OUT_OF_CORPUS]]

    final: list[EvalCase] = []
    for cat, cases in selected.items():
        if len(cases) != TARGET[cat]:
            raise ValueError(f"{cat}: {len(cases)} casos, se esperaban {TARGET[cat]}")
        ordered = sorted(cases, key=lambda c: c.case_id)
        rng.shuffle(ordered)
        if cat is EvalCategory.ADVERSARIAL:
            # La calibración no usa adversariales para τ, pero se estratifica por comportamiento.
            ans = [c for c in ordered if c.expected_behavior is ExpectedBehavior.ANSWER]
            abst = [c for c in ordered if c.expected_behavior is ExpectedBehavior.ABSTAIN]
            calib_ids = {c.case_id for c in ans[:2] + abst[:1]}
        else:
            calib_ids = {c.case_id for c in ordered[: CALIBRATION[cat]]}
        for c in ordered:
            split = EvalSplit.CALIBRATION if c.case_id in calib_ids else EvalSplit.TEST
            final.append(c.model_copy(update={"split": split}))
    return sorted(final, key=lambda c: c.case_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drafts", default=str(DEFAULT_DRAFTS_PATH))
    parser.add_argument("--reviews", default="eval/drafts")
    parser.add_argument("--out", default="eval/datasets/golden_v1.jsonl")
    args = parser.parse_args()

    drafts = load_drafts(args.drafts)
    sheets = sorted(Path(args.reviews).glob("review_*.md"))
    approved = apply_review(drafts, parse_review_sheets(sheets))
    final = select_and_split(approved)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "".join(json.dumps(c.model_dump(mode="json"), ensure_ascii=False) + "\n" for c in final),
        encoding="utf-8",
    )
    load_dataset(out)  # valida mezcla, split y estratificación
    print(f"{len(approved)} aprobados → {len(final)} congelados en {out}")


if __name__ == "__main__":
    main()
