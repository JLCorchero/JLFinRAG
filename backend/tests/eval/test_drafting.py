"""Tests de redacción, revisión y validación de los 96 borradores (Fase 4, T4.2)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
import yaml
from eval.drafting import (
    DEFAULT_DRAFTS_DIR,
    DEFAULT_DRAFTS_PATH,
    DraftCase,
    DraftLeakageResult,
    ReviewAction,
    ReviewDecision,
    apply_review,
    evaluate_drafts_leakage,
    load_drafts,
    parse_review_sheet,
    parse_review_sheets,
    render_review_sheets,
)
from eval.leakage import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_SMOKE_QUERIES_PATH,
    MAX_INTERNAL_DUPLICATE_COSINE,
    MAX_NGRAM_OVERLAP,
    MAX_SMOKE_E2E_COSINE,
    MAX_SMOKE_E2E_JACCARD,
    MIN_NO_NORMA_MENTION_RATIO,
    check_leakage,
    is_mica_aml_case,
    load_article_texts,
    load_e2e_queries,
    load_smoke_queries,
    mentions_norma,
)

from finrag.contracts.eval import EvalCase, EvalCategory, EvalSplit, ExpectedBehavior
from finrag.contracts.legal import Norma

_DORA_RTS_NORMAS = frozenset(
    {
        Norma.DORA_RTS_ICT_RISK,
        Norma.DORA_RTS_INCIDENTS,
        Norma.DORA_RTS_ICT_CONTRACTS,
    }
)
_UE_NORMAS = frozenset(
    {
        Norma.AI_ACT,
        Norma.DORA,
        Norma.MICA,
        Norma.DORA_RTS_ICT_RISK,
        Norma.DORA_RTS_INCIDENTS,
        Norma.DORA_RTS_ICT_CONTRACTS,
        Norma.MICA_RTS_CASP_AUTH,
    }
)
_BDE_NORMAS = frozenset(
    {
        Norma.BDE_CIRCULAR_2_2016,
        Norma.BDE_CIRCULAR_5_2012,
        Norma.BDE_CIRCULAR_1_2026,
    }
)


def _sample_drafts() -> list[DraftCase]:
    return [
        DraftCase(
            case_id="LK-001",
            question="¿Qué obligación de gobierno tecnológico recae sobre la dirección?",
            category=EvalCategory.LOOKUP,
            expected_behavior=ExpectedBehavior.ANSWER,
            split=EvalSplit.TEST,
            gold_article_ids=["DORA:art-5"],
            normas_involved=[Norma.DORA],
            reference_answer=(
                "El órgano de dirección asume la responsabilidad última del marco TIC."
            ),
            gold_labels=["DORA · Art. 5"],
            source_excerpt=(
                "El órgano de dirección de la entidad financiera definirá, aprobará y "
                "supervisará todas las disposiciones."
            ),
            url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
            rationale="Caso de prueba lookup.",
        ),
        DraftCase(
            case_id="MN-001",
            question="¿Cómo se coordinan ambos marcos regulatorios sobre resiliencia?",
            category=EvalCategory.MULTI_NORMA,
            expected_behavior=ExpectedBehavior.ANSWER,
            split=EvalSplit.TEST,
            gold_article_ids=["DORA:art-18", "DORA_RTS_INCIDENTS:art-1"],
            normas_involved=[Norma.DORA, Norma.DORA_RTS_INCIDENTS],
            reference_answer=(
                "La norma delegada concreta los criterios generales de clasificación."
            ),
            gold_labels=["DORA · Art. 18", "RTS DORA 2024/1772 · Art. 1"],
            source_excerpt=(
                "El número de clientes afectados por el incidente reflejará a todos "
                "los usuarios impedidos."
            ),
            url_oficial="https://eur-lex.europa.eu/eli/reg_del/2024/1772/oj/spa",
            rationale="Caso de prueba multi_norma.",
        ),
        DraftCase(
            case_id="OOC-001",
            question="¿Qué retención de IRPF aplica sobre depósitos bancarios a plazo?",
            category=EvalCategory.OUT_OF_CORPUS,
            expected_behavior=ExpectedBehavior.ABSTAIN,
            split=EvalSplit.TEST,
            gold_article_ids=[],
            normas_involved=[],
            rationale="Caso de prueba fuera de corpus.",
        ),
    ]


def test_borradores_reales_validan_mezcla_cobertura_y_reglas() -> None:
    drafts = load_drafts(DEFAULT_DRAFTS_PATH)
    assert len(drafts) == 96

    eval_cases = [draft.to_eval_case() for draft in drafts]
    assert len(eval_cases) == 96
    assert all(isinstance(case, EvalCase) for case in eval_cases)
    assert all(case.split is EvalSplit.TEST for case in eval_cases)

    # Prefijos por categoría y formato de case_id
    expected_prefix = {
        EvalCategory.LOOKUP: "LK-",
        EvalCategory.MULTI_NORMA: "MN-",
        EvalCategory.OUT_OF_CORPUS: "OOC-",
        EvalCategory.ADVERSARIAL: "ADV-",
    }
    for draft in drafts:
        assert draft.case_id.startswith(expected_prefix[draft.category])
        if draft.expected_behavior is ExpectedBehavior.ANSWER:
            assert draft.source_excerpt is not None
            assert len(draft.source_excerpt) <= 600
            assert draft.url_oficial is not None

    # Mezcla exacta: 38 / 24 / 20 / 14
    counts = Counter(draft.category for draft in drafts)
    assert counts[EvalCategory.LOOKUP] == 38
    assert counts[EvalCategory.MULTI_NORMA] == 24
    assert counts[EvalCategory.OUT_OF_CORPUS] == 20
    assert counts[EvalCategory.ADVERSARIAL] == 14

    # Adversariales: ~7 answer y ~7 abstain (exacto 7/7)
    adv_behaviors = Counter(
        draft.expected_behavior for draft in drafts if draft.category is EvalCategory.ADVERSARIAL
    )
    assert adv_behaviors[ExpectedBehavior.ANSWER] == 7
    assert adv_behaviors[ExpectedBehavior.ABSTAIN] == 7

    # Cobertura D2: cada uno de los 10 documentos con >= 2 lookup
    lookup_by_norma: Counter[Norma] = Counter()
    for draft in drafts:
        if draft.category is EvalCategory.LOOKUP:
            for norma in draft.normas_involved:
                lookup_by_norma[norma] += 1
    for norma in Norma:
        assert lookup_by_norma[norma] >= 2, f"{norma.value} tiene menos de 2 casos lookup"

    # Cobertura D2 multi_norma: DORA<->RTS DORA, MiCA<->RTS MiCA, AI Act<->DORA, BdE<->UE
    multi_pairs = [set(d.normas_involved) for d in drafts if d.category is EvalCategory.MULTI_NORMA]
    assert any(Norma.DORA in s and (s & _DORA_RTS_NORMAS) for s in multi_pairs)
    assert any(Norma.MICA in s and Norma.MICA_RTS_CASP_AUTH in s for s in multi_pairs)
    assert any(Norma.AI_ACT in s and Norma.DORA in s for s in multi_pairs)
    assert any((s & _BDE_NORMAS) and (s & _UE_NORMAS) for s in multi_pairs)

    # Caso trampa obligatorio: CBE 2/2016 Norma 8 (imagen, sin reproducir fórmula)
    trap_cases = [d for d in drafts if "BDE_CIRCULAR_2_2016:norma-8" in d.gold_article_ids]
    assert len(trap_cases) == 1
    trap = trap_cases[0]
    assert trap.category is EvalCategory.LOOKUP
    assert trap.expected_behavior is ExpectedBehavior.ANSWER
    assert trap.reference_answer is not None
    assert "BOE" in trap.reference_answer
    assert "imagen" in trap.reference_answer.casefold()

    # >= 40% de lookup + multi_norma sin nombrar la norma
    target = [d for d in drafts if d.category in {EvalCategory.LOOKUP, EvalCategory.MULTI_NORMA}]
    without_norma = sum(1 for d in target if not mentions_norma(d.question))
    assert without_norma / len(target) >= MIN_NO_NORMA_MENTION_RATIO

    # 0 casos sobre blanqueo en MiCA
    assert not any(is_mica_aml_case(case) for case in eval_cases)


def test_hojas_revision_generadas_existen_y_cumplen_formato() -> None:
    sheet_paths = sorted(DEFAULT_DRAFTS_DIR.glob("review_*.md"))
    assert len(sheet_paths) == 8
    for idx, path in enumerate(sheet_paths, start=1):
        assert path.name == f"review_{idx:02d}.md"
        content = path.read_text(encoding="utf-8")
        assert "## Instrucciones para la revisión" in content
        # Tras la revisión del usuario las líneas pueden ir rellenas (p. ej. "DECISIÓN:OK").
        assert len(re.findall(r"^DECISIÓN:", content, flags=re.MULTILINE)) == 12


@pytest.mark.corpus
def test_borradores_reales_gold_existen_y_pasan_anti_leakage() -> None:
    if not DEFAULT_CHUNKS_PATH.exists():
        pytest.skip(f"No existe '{DEFAULT_CHUNKS_PATH}': ejecuta `make ingest-parse`.")

    drafts = load_drafts(DEFAULT_DRAFTS_PATH)
    article_texts = load_article_texts(DEFAULT_CHUNKS_PATH)
    ref_queries = [*load_smoke_queries(), *load_e2e_queries()]

    # No reutilizar los artículos reservados de smoke_queries.yaml
    smoke_raw = yaml.safe_load(DEFAULT_SMOKE_QUERIES_PATH.read_text(encoding="utf-8"))
    smoke_articles = {aid for item in smoke_raw for aid in item.get("expected_article_ids", [])}

    for draft in drafts:
        for gid in draft.gold_article_ids:
            assert gid in article_texts, f"{draft.case_id}: '{gid}' no existe en chunks.jsonl"
            assert gid not in smoke_articles, f"{draft.case_id}: '{gid}' pertenece a smoke_queries"
        if draft.source_excerpt is not None:
            combined = "\n".join(article_texts[gid] for gid in draft.gold_article_ids)
            assert draft.source_excerpt in combined, (
                f"{draft.case_id}: source_excerpt no es subcadena literal del gold"
            )

    eval_cases = [draft.to_eval_case() for draft in drafts]
    report = check_leakage(
        eval_cases,
        article_texts=article_texts,
        reference_queries=ref_queries,
        similarity_backend=None,
    )
    assert report.passed is True, f"Violaciones anti-leakage: {report.violations}"

    for draft in drafts:
        assert draft.leakage.passed is True
        if draft.leakage.ngram_overlap is not None:
            assert draft.leakage.ngram_overlap <= MAX_NGRAM_OVERLAP
        assert draft.leakage.max_smoke_e2e_jaccard <= MAX_SMOKE_E2E_JACCARD
        if draft.leakage.max_smoke_e2e_cosine is not None:
            assert draft.leakage.max_smoke_e2e_cosine <= MAX_SMOKE_E2E_COSINE
        if draft.leakage.max_internal_cosine is not None:
            assert draft.leakage.max_internal_cosine <= MAX_INTERNAL_DUPLICATE_COSINE


def test_render_parse_apply_ida_y_vuelta(tmp_path: Path) -> None:
    drafts = _sample_drafts()
    article_texts = {
        "DORA:art-5": "Texto largo del artículo quinto de DORA.",
        "DORA:art-18": "Clasificación general.",
        "DORA_RTS_INCIDENTS:art-1": "Criterios detallados de clientes afectados.",
    }
    updated, report = evaluate_drafts_leakage(
        drafts,
        article_texts=article_texts,
        reference_queries=["¿Cuál es el horario de apertura de oficinas?"],
    )
    assert report.passed is True
    assert all(isinstance(d.leakage, DraftLeakageResult) for d in updated)

    sheets = render_review_sheets(updated, tmp_path, per_sheet=2)
    assert [p.name for p in sheets] == ["review_01.md", "review_02.md"]

    # Rellenar decisiones: LK-001 OK, MN-001 EDITAR, OOC-001 DESCARTAR
    sheet1 = sheets[0].read_text(encoding="utf-8")
    sheet1 = re.sub(
        r"^DECISIÓN: $",
        "DECISIÓN: OK",
        sheet1,
        count=1,
        flags=re.MULTILINE,
    )
    sheet1 = re.sub(
        r"^DECISIÓN: $",
        (
            'DECISIÓN: EDITAR: question="¿Qué criterios de clientes y contrapartes '
            'se combinan?"; split=calibration'
        ),
        sheet1,
        count=1,
        flags=re.MULTILINE,
    )
    sheets[0].write_text(sheet1, encoding="utf-8")

    sheet2 = sheets[1].read_text(encoding="utf-8")
    sheet2 = re.sub(
        r"^DECISIÓN: $",
        "DECISIÓN: DESCARTAR: redundante con otro caso",
        sheet2,
        count=1,
        flags=re.MULTILINE,
    )
    sheets[1].write_text(sheet2, encoding="utf-8")

    decisions = parse_review_sheets(sheets)
    assert [d.action for d in decisions] == [
        ReviewAction.OK,
        ReviewAction.EDITAR,
        ReviewAction.DESCARTAR,
    ]

    final_cases = apply_review(updated, decisions)
    assert len(final_cases) == 2
    assert final_cases[0].case_id == "LK-001"
    assert final_cases[1].case_id == "MN-001"
    assert final_cases[1].question == "¿Qué criterios de clientes y contrapartes se combinan?"
    assert final_cases[1].split is EvalSplit.CALIBRATION


def test_parse_review_sheet_rechaza_hojas_mal_formadas(tmp_path: Path) -> None:
    drafts = _sample_drafts()[:2]
    sheet_path = render_review_sheets(drafts, tmp_path, per_sheet=2)[0]
    base_text = sheet_path.read_text(encoding="utf-8")

    # 1. DECISIÓN vacía
    with pytest.raises(ValueError, match="DECISIÓN vacía"):
        parse_review_sheet(sheet_path)

    # 2. Falta línea DECISIÓN en un bloque
    missing_decision = re.sub(
        r"^DECISIÓN: $\n",
        "",
        base_text,
        count=1,
        flags=re.MULTILINE,
    )
    bad_missing = tmp_path / "missing.md"
    bad_missing.write_text(missing_decision, encoding="utf-8")
    with pytest.raises(ValueError, match="falta la línea 'DECISIÓN:'"):
        parse_review_sheet(bad_missing)

    # 3. Cabecera mal formada
    bad_header = tmp_path / "bad_header.md"
    bad_header.write_text(
        base_text.replace("### LK-001 · lookup · answer", "### LK001 mal"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="cabecera de caso mal formada"):
        parse_review_sheet(bad_header)

    # 4. Acción desconocida
    bad_action = tmp_path / "bad_action.md"
    bad_action.write_text(
        re.sub(r"^DECISIÓN: $", "DECISIÓN: APROBAR", base_text, count=1, flags=re.MULTILINE),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="acción de DECISIÓN desconocida"):
        parse_review_sheet(bad_action)

    # 5. Campo no editable en EDITAR
    bad_field = tmp_path / "bad_field.md"
    bad_field.write_text(
        re.sub(
            r"^DECISIÓN: $",
            "DECISIÓN: EDITAR: case_id=LK-999",
            base_text,
            count=1,
            flags=re.MULTILINE,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="campo no editable"):
        parse_review_sheet(bad_field)

    # 6. EDITAR sin '='
    bad_syntax = tmp_path / "bad_syntax.md"
    bad_syntax.write_text(
        re.sub(
            r"^DECISIÓN: $",
            "DECISIÓN: EDITAR: solo texto",
            base_text,
            count=1,
            flags=re.MULTILINE,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="falta '='"):
        parse_review_sheet(bad_syntax)

    # 7. Hoja sin casos
    empty_sheet = tmp_path / "empty.md"
    empty_sheet.write_text("# Hoja vacía\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no contiene ningún caso"):
        parse_review_sheet(empty_sheet)


def test_apply_review_rechaza_inconsistencias() -> None:
    drafts = _sample_drafts()[:2]

    with pytest.raises(ValueError, match="faltan decisiones"):
        apply_review(drafts, [ReviewDecision(case_id="LK-001", action=ReviewAction.OK)])

    with pytest.raises(ValueError, match="case_id inexistentes"):
        apply_review(
            drafts,
            [
                ReviewDecision(case_id="LK-001", action=ReviewAction.OK),
                ReviewDecision(case_id="MN-001", action=ReviewAction.OK),
                ReviewDecision(case_id="LK-999", action=ReviewAction.OK),
            ],
        )

    with pytest.raises(ValueError, match="EvalCase inválido"):
        apply_review(
            drafts,
            [
                ReviewDecision(
                    case_id="LK-001",
                    action=ReviewAction.EDITAR,
                    updates={"expected_behavior": "abstain"},
                ),
                ReviewDecision(case_id="MN-001", action=ReviewAction.OK),
            ],
        )
