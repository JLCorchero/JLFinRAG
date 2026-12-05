"""Tests del detector anti-leakage y reglas D3 (eval/leakage.py)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest
from eval.leakage import (
    MAX_INTERNAL_DUPLICATE_COSINE,
    MAX_NGRAM_OVERLAP,
    MAX_SMOKE_E2E_COSINE,
    MAX_SMOKE_E2E_JACCARD,
    MIN_NO_NORMA_MENTION_RATIO,
    BgeM3SimilarityBackend,
    check_leakage,
    cosine_similarity,
    detect_norma_mentions,
    is_mica_aml_case,
    load_article_texts,
    load_e2e_queries,
    load_smoke_queries,
    mentions_norma,
    ngram_overlap,
    token_jaccard,
)

from finrag.contracts.eval import EvalCase, EvalCategory, EvalSplit, ExpectedBehavior
from finrag.contracts.legal import LegalChunk, Norma, UnitType


class _FakeSimilarityBackend:
    """Backend determinista sin modelos para probar los umbrales de coseno."""

    def __init__(self, vectors_by_prefix: dict[str, tuple[float, ...]]) -> None:
        self._vectors = vectors_by_prefix

    def encode(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        out: list[tuple[float, ...]] = []
        for idx, text in enumerate(texts):
            matched = next(
                (vec for prefix, vec in self._vectors.items() if prefix in text),
                None,
            )
            if matched is None:
                # Vectores ortogonales distintos por defecto
                vec = [0.0] * (len(texts) + 4)
                vec[idx % len(vec)] = 1.0
                out.append(tuple(vec))
            else:
                out.append(matched)
        return out


def _case(
    case_id: str,
    question: str,
    *,
    category: EvalCategory = EvalCategory.LOOKUP,
    behavior: ExpectedBehavior = ExpectedBehavior.ANSWER,
    gold: list[str] | None = None,
    normas: list[Norma] | None = None,
) -> EvalCase:
    gold_ids = (
        gold
        if gold is not None
        else (["DORA:art-1"] if behavior is ExpectedBehavior.ANSWER else [])
    )
    normas_inv = (
        normas if normas is not None else sorted({Norma(g.split(":", 1)[0]) for g in gold_ids})
    )
    return EvalCase(
        case_id=case_id,
        question=question,
        category=category,
        expected_behavior=behavior,
        split=EvalSplit.TEST,
        gold_article_ids=gold_ids,
        normas_involved=normas_inv,
        reference_answer="Resumen de referencia." if behavior is ExpectedBehavior.ANSWER else None,
    )


def test_constantes_d3_fijadas() -> None:
    assert MAX_NGRAM_OVERLAP == 0.10
    assert MAX_SMOKE_E2E_JACCARD == 0.40
    assert MAX_SMOKE_E2E_COSINE == 0.80
    assert MAX_INTERNAL_DUPLICATE_COSINE == 0.85
    assert MIN_NO_NORMA_MENTION_RATIO == 0.40


def test_ngram_overlap_positivo_y_negativo() -> None:
    article = (
        "Las entidades financieras mantendrán políticas sólidas de continuidad del negocio "
        "y planes de respuesta y recuperación ante incidentes graves."
    )
    copiada = (
        "¿Deben las entidades financieras mantendrán políticas sólidas de continuidad del negocio?"
    )
    parafraseada = "¿Qué planes preventivos exige la regulación ante fallos operativos severos?"

    assert ngram_overlap(copiada, article) > MAX_NGRAM_OVERLAP
    assert ngram_overlap(parafraseada, article) == 0.0
    assert ngram_overlap("¿Es obligatorio?", article) == 0.0


def test_token_jaccard_y_fuentes_reales_smoke_e2e() -> None:
    smoke = load_smoke_queries()
    e2e = load_e2e_queries()
    assert len(smoke) == 8
    assert len(e2e) == 3

    identica = smoke[0]
    distinta = (
        "¿Cuál es el plazo de conservación de registros en la Central de Información de Riesgos?"
    )
    assert token_jaccard(identica, smoke[0]) == pytest.approx(1.0)
    assert token_jaccard(distinta, smoke[0]) <= MAX_SMOKE_E2E_JACCARD


def test_detector_menciones_norma_y_sin_falsos_positivos() -> None:
    assert Norma.DORA in detect_norma_mentions("¿Qué exige DORA sobre pruebas de resiliencia?")
    assert Norma.MICA in detect_norma_mentions("¿Cómo regula MiCA la custodia?")
    assert Norma.AI_ACT in detect_norma_mentions("Según el Reglamento de IA, ¿qué es alto riesgo?")
    assert Norma.BDE_CIRCULAR_2_2016 in detect_norma_mentions(
        "¿Qué dispone la Circular 2/2016 sobre el colchón anticíclico?"
    )
    # Palabras que contienen "dora" o "ria" como subcadena no deben disparar detección
    assert not mentions_norma(
        "¿Qué obligaciones tiene la entidad bancaria trabajadora y secretaria?"
    )


def test_exclusion_blanqueo_en_mica() -> None:
    prohibido_art = _case(
        "EV-001",
        "¿Qué documentación exige la autorización de proveedores de criptoactivos?",
        gold=["MICA_RTS_CASP_AUTH:art-6"],
    )
    prohibido_texto = _case(
        "EV-002",
        "¿Qué controles de blanqueo de capitales exige MiCA a los emisores?",
        gold=["MICA:art-10"],
    )
    permitido = _case(
        "EV-003",
        "¿Qué requisitos de gobierno interno exige MiCA a los emisores de fichas?",
        gold=["MICA:art-10"],
    )
    assert is_mica_aml_case(prohibido_art) is True
    assert is_mica_aml_case(prohibido_texto) is True
    assert is_mica_aml_case(permitido) is False


def test_check_leakage_con_backend_simulado_positivos_y_negativos() -> None:
    article_texts = {
        "DORA:art-1": "El presente reglamento fija requisitos uniformes de seguridad de redes.",
        "AI_ACT:art-1": "Objeto del marco armonizado para sistemas de inteligencia artificial.",
    }
    ref_queries = ["¿Qué exige DORA sobre copias de seguridad?"]

    casos_limpios = [
        _case(
            "EV-001",
            "¿Qué alcance tiene el marco de resiliencia operativa digital?",
            gold=["DORA:art-1"],
        ),
        _case(
            "EV-002",
            "¿Cuál es el propósito principal de la regulación europea sobre algoritmos?",
            gold=["AI_ACT:art-1"],
        ),
    ]
    backend_limpio = _FakeSimilarityBackend(
        {
            "alcance": (1.0, 0.0, 0.0),
            "propósito": (0.0, 1.0, 0.0),
            "copias de seguridad": (0.0, 0.0, 1.0),
        }
    )
    report_ok = check_leakage(
        casos_limpios,
        article_texts=article_texts,
        reference_queries=ref_queries,
        similarity_backend=backend_limpio,
    )
    assert report_ok.passed is True
    assert report_ok.embeddings_checked is True
    assert report_ok.no_norma_mention_ratio == pytest.approx(1.0)

    # Caso con coseno alto contra smoke, duplicado interno y >60% mencionando la norma
    casos_con_fuga = [
        _case("EV-001", "¿Qué exige DORA sobre respaldos?", gold=["DORA:art-1"]),
        _case("EV-002", "¿Qué exige DORA sobre respaldos?", gold=["DORA:art-1"]),
    ]
    backend_fuga = _FakeSimilarityBackend(
        {
            "respaldos": (1.0, 0.0, 0.0),
            "copias de seguridad": (0.9, math.sqrt(1 - 0.81), 0.0),  # coseno = 0.9 > 0.80
        }
    )
    report_fail = check_leakage(
        casos_con_fuga,
        article_texts=article_texts,
        reference_queries=ref_queries,
        similarity_backend=backend_fuga,
    )
    assert report_fail.passed is False
    rules = {v.rule for v in report_fail.violations}
    assert "smoke_e2e_cosine" in rules
    assert "internal_duplicate_cosine" in rules
    assert "no_norma_mention_ratio" in rules


def test_load_article_texts_concatena_subchunks_en_orden(tmp_path: Path) -> None:
    chunks_path = tmp_path / "chunks.jsonl"
    c1 = LegalChunk(
        chunk_id="32022R2554:art-1:1",
        doc_id="32022R2554",
        norma=Norma.DORA,
        short_label="DORA",
        unit_type=UnitType.ARTICULO,
        unit_id="art-1",
        article_id="DORA:art-1",
        articulo="1",
        text="Segundo párrafo.",
        sub_chunk_index=1,
        sub_chunk_total=2,
        token_count=3,
        content_hash=LegalChunk.hash_text("Segundo párrafo."),
        fecha_vigencia=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
    )
    c0 = LegalChunk(
        chunk_id="32022R2554:art-1:0",
        doc_id="32022R2554",
        norma=Norma.DORA,
        short_label="DORA",
        unit_type=UnitType.ARTICULO,
        unit_id="art-1",
        article_id="DORA:art-1",
        articulo="1",
        text="Primer párrafo.",
        sub_chunk_index=0,
        sub_chunk_total=2,
        token_count=3,
        content_hash=LegalChunk.hash_text("Primer párrafo."),
        fecha_vigencia=date(2025, 1, 17),
        url_oficial="https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa",
    )
    # Escribir desordenado para verificar la ordenación por sub_chunk_index
    chunks_path.write_text(f"{c1.model_dump_json()}\n{c0.model_dump_json()}\n", encoding="utf-8")

    texts = load_article_texts(chunks_path)
    assert texts == {"DORA:art-1": "Primer párrafo.\nSegundo párrafo."}


def test_cosine_similarity_y_backend_perezoso() -> None:
    assert cosine_similarity((1.0, 0.0), (0.0, 1.0)) == pytest.approx(0.0)
    assert cosine_similarity((0.0, 0.0), (1.0, 0.0)) == 0.0
    backend = BgeM3SimilarityBackend()
    assert backend._embedder is None
