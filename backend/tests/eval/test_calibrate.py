"""Tests TDD en rojo para la calibración de τ y análisis de saturación (Fase 4, T4.5)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from eval.calibrate import (
    INSTABILITY_THRESHOLD_LOGIT,
    TauProposal,
    binary_calibration_labels,
    build_reranker_slug,
    build_tau_proposal,
    candidate_tau_logits,
    compute_logit_histogram,
    compute_saturation_rate,
    compute_signal_from_logits,
    cross_validate_tau,
    filter_calibration_cases,
    logit_to_probability_checked,
    predict_abstain,
    render_tau_proposal_markdown,
    select_gate_signal,
    select_top_k_candidates,
    stable_sigmoid_f64,
    stratified_kfold_indices,
    sweep_best_tau_logit,
    validate_calibration_cases,
    write_tau_proposal,
)
from eval.config import GateSignal

from finrag.contracts.eval import (
    EvalCase,
    EvalCategory,
    EvalSplit,
    ExpectedBehavior,
)
from finrag.contracts.legal import Norma


def _make_eval_case(
    case_id: str,
    *,
    category: EvalCategory,
    split: EvalSplit = EvalSplit.CALIBRATION,
    expected_behavior: ExpectedBehavior | None = None,
) -> EvalCase:
    if expected_behavior is None:
        expected_behavior = (
            ExpectedBehavior.ABSTAIN
            if category is EvalCategory.OUT_OF_CORPUS
            else ExpectedBehavior.ANSWER
        )
    if expected_behavior is ExpectedBehavior.ANSWER:
        if category is EvalCategory.MULTI_NORMA:
            gold = ["DORA:art-1", "AI_ACT:art-2"]
            normas = [Norma.DORA, Norma.AI_ACT]
        else:
            gold = ["DORA:art-1"]
            normas = [Norma.DORA]
        ref = "Respuesta de referencia."
    else:
        gold = []
        normas = []
        ref = None

    return EvalCase(
        case_id=case_id,
        question=f"Pregunta sintética de prueba para {case_id}",
        category=category,
        expected_behavior=expected_behavior,
        split=split,
        gold_article_ids=gold,
        normas_involved=normas,
        reference_answer=ref,
    )


def _make_21_calibration_cases() -> list[EvalCase]:
    """Genera 21 casos in_tau_calibration: 10 lookup, 6 multi_norma, 5 out_of_corpus."""
    cases: list[EvalCase] = []
    for i in range(1, 11):
        cases.append(_make_eval_case(f"LK-{i:03d}", category=EvalCategory.LOOKUP))
    for i in range(1, 7):
        cases.append(_make_eval_case(f"MN-{i:03d}", category=EvalCategory.MULTI_NORMA))
    for i in range(1, 6):
        cases.append(_make_eval_case(f"OC-{i:03d}", category=EvalCategory.OUT_OF_CORPUS))
    return cases


# ---------------------------------------------------------------------------
# CA1: Solo casos in_tau_calibration; rechaza test y adversarial
# ---------------------------------------------------------------------------


def test_ca1_rechaza_casos_test_y_adversarial() -> None:
    cal_lookup = _make_eval_case(
        "LK-001", category=EvalCategory.LOOKUP, split=EvalSplit.CALIBRATION
    )
    cal_out = _make_eval_case(
        "OC-001", category=EvalCategory.OUT_OF_CORPUS, split=EvalSplit.CALIBRATION
    )
    test_case = _make_eval_case("LK-002", category=EvalCategory.LOOKUP, split=EvalSplit.TEST)
    adv_cal_case = _make_eval_case(
        "AD-001", category=EvalCategory.ADVERSARIAL, split=EvalSplit.CALIBRATION
    )

    assert validate_calibration_cases([cal_lookup, cal_out]) == [cal_lookup, cal_out]

    with pytest.raises(ValueError):
        validate_calibration_cases([cal_lookup, test_case])

    with pytest.raises(ValueError):
        validate_calibration_cases([cal_lookup, adv_cal_case])

    with pytest.raises(ValueError):
        validate_calibration_cases([])

    filtered = filter_calibration_cases([cal_lookup, test_case, adv_cal_case, cal_out])
    assert filtered == [cal_lookup, cal_out]


# ---------------------------------------------------------------------------
# CA2: Tarea binaria (positivo = out_of_corpus, abstenerse si señal < tau)
# ---------------------------------------------------------------------------


def test_ca2_etiquetas_binarias_y_regla_abstencion() -> None:
    cases = [
        _make_eval_case("LK-001", category=EvalCategory.LOOKUP),
        _make_eval_case("MN-001", category=EvalCategory.MULTI_NORMA),
        _make_eval_case("OC-001", category=EvalCategory.OUT_OF_CORPUS),
    ]
    assert binary_calibration_labels(cases) == [False, False, True]

    # Señal < tau_logit => abstenerse (True); señal == tau_logit => no abstenerse (False)
    assert predict_abstain([-1.0, 0.0, 1.5], tau_logit=0.0) == [True, False, False]


# ---------------------------------------------------------------------------
# CA3: Barrido exacto en logits, desempate, repetidos y clase única
# ---------------------------------------------------------------------------


def test_ca3_barrido_exacto_calculado_a_mano() -> None:
    # Cálculo a mano:
    # Señales ordenadas: [-2.0 (pos), -1.0 (pos), 1.0 (neg), 3.0 (neg)]
    # Candidatos:
    #   debajo mín: -3.0 -> pred [F, F, F, F] -> F1 = 0.0
    #   punto medio(-2, -1) = -1.5 -> pred [T, F, F, F] -> TP=1, FP=0, FN=1 -> P=1, R=0.5, F1=2/3
    #   punto medio(-1,  1) =  0.0 -> pred [T, T, F, F] -> TP=2, FP=0, FN=0 -> F1 = 1.0 (ÓPTIMO)
    #   punto medio( 1,  3) =  2.0 -> pred [T, T, T, F] -> TP=2, FP=1, FN=0 -> P=2/3, R=1, F1=0.8
    #   encima máx: 4.0 -> pred [T, T, T, T] -> TP=2, FP=2, FN=0 -> P=0.5, R=1, F1=2/3
    signals = [1.0, -2.0, 3.0, -1.0]
    y_true = [False, True, False, True]

    cands = candidate_tau_logits(signals)
    assert cands == pytest.approx([-3.0, -1.5, 0.0, 2.0, 4.0])

    result = sweep_best_tau_logit(signals, y_true)
    assert result.tau_logit == pytest.approx(0.0)
    assert result.f1 == pytest.approx(1.0)
    assert result.precision == pytest.approx(1.0)
    assert result.recall == pytest.approx(1.0)


def test_ca3_desempate_gana_tau_mas_bajo() -> None:
    # Cálculo a mano (empate exacto en F1 = 2/3):
    # Señales ordenadas: [-2.0 (pos), 0.0 (neg), 2.0 (neg), 4.0 (pos)]
    # Candidatos: [-3.0, -1.0, 1.0, 3.0, 5.0]
    #   tau = -3.0 -> [F, F, F, F] -> F1 = 0.0
    #   tau = -1.0 -> [T, F, F, F] -> TP=1, FP=0, FN=1 -> F1 = 2/3  <-- EMPATE (más bajo)
    #   tau =  1.0 -> [T, T, F, F] -> TP=1, FP=1, FN=1 -> F1 = 0.5
    #   tau =  3.0 -> [T, T, T, F] -> TP=1, FP=2, FN=1 -> F1 = 0.4
    #   tau =  5.0 -> [T, T, T, T] -> TP=2, FP=2, FN=0 -> F1 = 2/3  <-- EMPATE
    signals = [-2.0, 0.0, 2.0, 4.0]
    y_true = [True, False, False, True]

    result = sweep_best_tau_logit(signals, y_true)
    assert result.f1 == pytest.approx(2.0 / 3.0)
    assert result.tau_logit == pytest.approx(-1.0)


def test_ca3_logits_repetidos_y_todos_una_clase() -> None:
    # Logits repetidos: valores distintos son [-1.0, 1.0]
    # Candidatos: [-2.0, 0.0, 2.0]
    # [-1.0 (pos), -1.0 (pos), 1.0 (neg), 1.0 (neg)] -> óptimo en tau=0.0 con F1=1.0
    rep_signals = [-1.0, -1.0, 1.0, 1.0]
    rep_y = [True, True, False, False]
    assert candidate_tau_logits(rep_signals) == pytest.approx([-2.0, 0.0, 2.0])
    rep_res = sweep_best_tau_logit(rep_signals, rep_y)
    assert rep_res.tau_logit == pytest.approx(0.0)
    assert rep_res.f1 == pytest.approx(1.0)

    # Todos negativos (ninguno debe abstenerse): F1=0.0 para todos los candidatos;
    # por desempate gana el candidato más bajo (-1.0 - 1.0 = -2.0).
    all_neg_res = sweep_best_tau_logit([-1.0, 1.0], [False, False])
    assert all_neg_res.f1 == pytest.approx(0.0)
    assert all_neg_res.tau_logit == pytest.approx(-2.0)

    # Todos positivos (todos deben abstenerse):
    # Candidatos: [-2.0, 0.0, 2.0]
    # tau=-2.0 -> F1=0.0; tau=0.0 -> TP=1,FN=1 -> F1=2/3; tau=2.0 -> TP=2,FN=0 -> F1=1.0
    all_pos_res = sweep_best_tau_logit([-1.0, 1.0], [True, True])
    assert all_pos_res.f1 == pytest.approx(1.0)
    assert all_pos_res.tau_logit == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# CA4: CV estratificada 5 folds, mediana, varianza, un negativo por fold, inestabilidad
# ---------------------------------------------------------------------------


def test_ca4_cv_estratificada_un_negativo_por_fold_y_determinismo() -> None:
    # 21 casos: 16 contestables (negativos) y 5 out_of_corpus (positivos).
    # En 5 folds estratificados, cada fold de validación tiene exactamente 1 positivo
    # y 3 o 4 negativos.
    y_true = [False] * 16 + [True] * 5
    folds_a = stratified_kfold_indices(y_true, n_splits=5, seed=42)
    folds_b = stratified_kfold_indices(y_true, n_splits=5, seed=42)
    assert folds_a == folds_b
    assert len(folds_a) == 5

    all_val: list[int] = []
    for train_idx, val_idx in folds_a:
        assert set(train_idx).isdisjoint(set(val_idx))
        assert len(train_idx) + len(val_idx) == 21
        val_pos = sum(1 for i in val_idx if y_true[i])
        val_neg = sum(1 for i in val_idx if not y_true[i])
        assert val_pos == 1
        assert val_neg in (3, 4)
        all_val.extend(val_idx)
    assert sorted(all_val) == list(range(21))

    # También probamos el caso inverso: 16 positivos y 5 negativos (un solo negativo por fold)
    y_inv = [True] * 16 + [False] * 5
    folds_inv = stratified_kfold_indices(y_inv, n_splits=5, seed=42)
    for _, val_idx in folds_inv:
        assert sum(1 for i in val_idx if not y_inv[i]) == 1

    # Señales perfectamente separables: negativos en 2.0, positivos en -2.0
    # En cada fold de train hay 12-13 negativos en 2.0 y 4 positivos en -2.0 -> óptimo = 0.0
    signals = [2.0] * 16 + [-2.0] * 5
    cv = cross_validate_tau(signals, y_true, n_splits=5, seed=42)
    assert cv.tau_logit == pytest.approx(0.0)
    assert cv.fold_taus == pytest.approx([0.0, 0.0, 0.0, 0.0, 0.0])
    assert cv.fold_f1s == pytest.approx([1.0, 1.0, 1.0, 1.0, 1.0])
    assert cv.tau_variance == pytest.approx(0.0)
    assert cv.tau_range == pytest.approx(0.0)
    assert cv.unstable is False
    assert cv.global_tau_logit == pytest.approx(0.0)
    assert cv.global_f1 == pytest.approx(1.0)


def test_ca4_marca_unstable_si_rango_supera_umbral() -> None:
    # Cálculo a mano:
    # 5 folds (5 negs en 10.0; 4 pos en 0.0 y 1 pos en 8.0):
    # - Fold sin 8.0 en train -> pos=0.0, neg=10.0 -> punto medio = 5.0
    # - Folds con 8.0 en train -> pos=[0.0, 8.0], neg=10.0 -> óptimo = punto medio(8, 10) = 9.0
    # Rango = 9.0 - 5.0 = 4.0 > INSTABILITY_THRESHOLD_LOGIT (2.0) -> unstable=True
    signals = [10.0, 10.0, 10.0, 10.0, 10.0, 0.0, 0.0, 0.0, 0.0, 8.0]
    y_true = [False, False, False, False, False, True, True, True, True, True]

    cv = cross_validate_tau(
        signals, y_true, n_splits=5, seed=42, instability_threshold=INSTABILITY_THRESHOLD_LOGIT
    )
    assert cv.tau_range == pytest.approx(4.0)
    assert cv.unstable is True


# ---------------------------------------------------------------------------
# CA5: Conversión a probabilidad float64 estable y detección de colapso (P2-2)
# ---------------------------------------------------------------------------


def test_ca5_sigmoide_estable_y_deteccion_colapso_float64() -> None:
    assert stable_sigmoid_f64(0.0) == pytest.approx(0.5)
    assert stable_sigmoid_f64(-1000.0) == 0.0
    assert stable_sigmoid_f64(1000.0) == 1.0

    # Caso sin colapso
    prob = logit_to_probability_checked(2.0, [-1.0, 0.0, 4.0])
    assert prob == pytest.approx(1.0 / (1.0 + math.exp(-2.0)))

    # Caso con colapso en float64: para logits >= ~37, sigmoid(z) == 1.0 exacto en IEEE-754 float64
    with pytest.raises(ValueError, match=r"colapso|float64"):
        logit_to_probability_checked(40.0, [38.0, 42.0])


# ---------------------------------------------------------------------------
# CA6: Señales max y mean_top2, final vacío y un solo chunk
# ---------------------------------------------------------------------------


def test_ca6_senales_max_mean_top2_y_bordes() -> None:
    assert compute_signal_from_logits([1.0, 5.0, 3.0], GateSignal.MAX) == pytest.approx(5.0)
    assert compute_signal_from_logits([1.0, 5.0, 3.0], GateSignal.MEAN_TOP2) == pytest.approx(4.0)

    # mean_top2 con un solo chunk -> devuelve ese único logit
    assert compute_signal_from_logits([2.5], GateSignal.MEAN_TOP2) == pytest.approx(2.5)

    # final vacío -> -inf y se abstiene para cualquier tau finito
    empty_max = compute_signal_from_logits([], GateSignal.MAX)
    empty_mean = compute_signal_from_logits([], GateSignal.MEAN_TOP2)
    assert math.isinf(empty_max) and empty_max < 0
    assert math.isinf(empty_mean) and empty_mean < 0
    assert predict_abstain([empty_max, empty_mean], tau_logit=-100.0) == [True, True]


# ---------------------------------------------------------------------------
# CA7: Selección de señal (max vs mean_top2) y top-k de candidatos
# ---------------------------------------------------------------------------


def test_ca7_seleccion_senal_gate_empate_y_mejora_estricta() -> None:
    # 10 casos (5 neg, 5 pos):
    # Si ambos max y mean_top2 separan perfectamente (F1 = 1.0 en ambos), NO es estrictamente mayor
    # -> se mantiene MAX.
    y_true = [False] * 5 + [True] * 5
    logits_tie = [[3.0, 2.0]] * 5 + [[-2.0, -3.0]] * 5
    sel_tie = select_gate_signal(logits_tie, y_true, n_splits=5, seed=42)
    assert sel_tie.selected_signal is GateSignal.MAX
    assert sel_tie.max_calibration_f1 == pytest.approx(1.0)
    assert sel_tie.mean_top2_calibration_f1 == pytest.approx(1.0)

    # Ahora hacemos que MAX falle mientras MEAN_TOP2 separa perfectamente:
    # Negativos (contestables): [4.0, 3.0] -> max=4.0, mean_top2=3.5
    # Positivos (out_of_corpus con 1 pico falso): [4.5, -5.0] -> max=4.5 (se mezcla con negs!),
    #   pero mean_top2 = -0.25 (< 3.5, separable al 100%!)
    logits_mean_wins = [[4.0, 3.0]] * 5 + [[4.5, -5.0]] * 5
    sel_mean = select_gate_signal(logits_mean_wins, y_true, n_splits=5, seed=42)
    assert sel_mean.selected_signal is GateSignal.MEAN_TOP2
    assert sel_mean.mean_top2_calibration_f1 > sel_mean.max_calibration_f1


def test_ca7_seleccion_top_k_menor_que_no_pierde_recall() -> None:
    # Para k=10 la media es 0.75 (< 0.85 de k=20); para k=15 es 0.85 (>= 0.85) -> elige 15.
    recall_by_k = {
        10: [0.5, 1.0],  # media 0.75
        15: [0.7, 1.0],  # media 0.85
        20: [0.7, 1.0],  # media 0.85
    }
    sel = select_top_k_candidates(recall_by_k, candidate_ks=(10, 15, 20), reference_k=20)
    assert sel.selected_top_k == 15
    assert sel.mean_recall_by_k[10] == pytest.approx(0.75)
    assert sel.mean_recall_by_k[15] == pytest.approx(0.85)
    assert sel.mean_recall_by_k[20] == pytest.approx(0.85)


# ---------------------------------------------------------------------------
# CA8 y CA9: Salida JSON + Markdown, histograma, saturación, prohibido eval/config
# ---------------------------------------------------------------------------


def test_ca8_y_ca9_propuesta_completa_sin_modelos_y_prohibicion_config(tmp_path: Path) -> None:
    cases = _make_21_calibration_cases()
    # 16 contestables con logits altos (algunos > 7.0 para saturar > 0.999)
    # sigmoid(7.0) ≈ 0.999089 > 0.999; sigmoid(0.0) = 0.5 <= 0.999
    logits_by_case = [[8.0, 6.0] for _ in range(16)] + [[-2.0, -3.0] for _ in range(5)]
    recall_by_k = {10: [0.9] * 16, 15: [0.9] * 16, 20: [0.9] * 16}

    # Saturación: 16 de 21 señales max tienen logit=8.0 (sigmoid > 0.999) -> 16/21
    y_true = binary_calibration_labels(cases)
    max_signals = [compute_signal_from_logits(ls, GateSignal.MAX) for ls in logits_by_case]
    assert compute_saturation_rate(max_signals) == pytest.approx(16.0 / 21.0)

    hist = compute_logit_histogram(max_signals, y_true)
    assert sum(hist.abstain_counts) == 5
    assert sum(hist.answer_counts) == 16

    slug = build_reranker_slug("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "transformers")
    assert slug == "mmarco-mminilmv2-l12-h384-v1_transformers"

    proposal = build_tau_proposal(
        cases=cases,
        logits_by_case=logits_by_case,
        recall_by_k=recall_by_k,
        reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        reranker_backend="transformers",
        dataset_version_str="deadbeef" * 8 + "1234567890ab",
        git_sha="abc1234",
    )
    assert isinstance(proposal, TauProposal)
    assert proposal.top_k == 10
    assert proposal.signal is GateSignal.MAX
    assert proposal.tau_logit == pytest.approx(3.0)
    assert proposal.tau == pytest.approx(stable_sigmoid_f64(3.0))
    assert proposal.saturation_rate == pytest.approx(16.0 / 21.0)
    assert proposal.unstable is False
    assert len(proposal.fold_f1s) == 5
    assert len(proposal.fold_taus) == 5

    md = render_tau_proposal_markdown(proposal)
    assert "mmarco-mMiniLMv2-L12-H384-v1" in md
    assert "tau_logit" in md or "τ" in md

    json_path, md_path = write_tau_proposal(proposal, out_dir=tmp_path)
    assert json_path.name == f"tau_proposal_{slug}.json"
    assert md_path.name == f"tau_proposal_{slug}.md"
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["tau_logit"] == pytest.approx(3.0)
    assert loaded["dataset_version"] == proposal.dataset_version
    assert loaded["git_sha"] == "abc1234"
    assert loaded["reranker"] == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"

    # Nunca debe escribir en eval/config/
    with pytest.raises(ValueError):
        write_tau_proposal(proposal, out_dir=Path("eval/config"))


def test_ca8_incluye_recall_por_k(tmp_path: Path) -> None:
    cases = _make_21_calibration_cases()
    answer_cases = [c for c in cases if c.expected_behavior is ExpectedBehavior.ANSWER]
    assert len(answer_cases) == 16

    logits_by_case = [[6.0, 4.0] for _ in range(16)] + [[-2.0, -3.0] for _ in range(5)]
    recall_10 = [0.5 if i == 0 else 1.0 for i in range(16)]
    recall_15 = [1.0] * 16
    recall_20 = [1.0] * 16
    recall_by_k = {10: recall_10, 15: recall_15, 20: recall_20}

    proposal = build_tau_proposal(
        cases=cases,
        logits_by_case=logits_by_case,
        recall_by_k=recall_by_k,
        reranker_model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        reranker_backend="transformers",
        dataset_version_str="deadbeef" * 8 + "1234567890ab",
        git_sha="abc1234",
    )

    assert proposal.top_k == 15
    assert proposal.mean_recall_by_k[10] == pytest.approx(15.5 / 16.0)
    assert proposal.mean_recall_by_k[15] == pytest.approx(1.0)
    assert proposal.mean_recall_by_k[20] == pytest.approx(1.0)
    assert len(proposal.recall_by_case_k) == 16
    first_id = answer_cases[0].case_id
    assert proposal.recall_by_case_k[first_id][10] == pytest.approx(0.5)
    assert proposal.recall_by_case_k[first_id][15] == pytest.approx(1.0)
    assert proposal.recall_by_case_k[first_id][20] == pytest.approx(1.0)

    json_path, md_path = write_tau_proposal(proposal, out_dir=tmp_path)
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["mean_recall_by_k"]["10"] == pytest.approx(15.5 / 16.0)
    assert loaded["mean_recall_by_k"]["15"] == pytest.approx(1.0)
    assert loaded["mean_recall_by_k"]["20"] == pytest.approx(1.0)
    assert loaded["recall_by_case_k"][first_id]["10"] == pytest.approx(0.5)

    md = md_path.read_text(encoding="utf-8")
    assert "Recall@5" in md
    assert "k=10" in md and "k=15" in md and "k=20" in md
