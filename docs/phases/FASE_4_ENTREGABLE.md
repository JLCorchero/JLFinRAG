# Fase 4: Dataset dorado, evaluación y ablation (entregable)

- **Rama:** `fase-4-eval` (34 commits sobre `main`)
- **Estado:** pendiente de la auditoría de cierre de Neon.
- **Pendiente sin bloqueo:** B1, B2 y B5 del nivel B. Dependen del límite de 200.000 tokens/día de Groq y corren en segundo plano, reanudándose desde la caché.

## 1. Resultado
- **Dataset dorado `golden_v1`:** 80 casos revisados por el usuario.
  - Por tipo: 32 lookup, 20 multi-norma, 16 fuera de corpus y 12 adversariales.
  - Split determinista: 24 de `calibration` y 56 de `test`.
- **Pipeline de evaluación:**
  - recuperación: Recall@5, MRR y NDCG@5;
  - generación: Citation Precision y Recall, y RAGAS (Faithfulness y Answer Relevancy);
  - Abstention F1 de capa 1 y extremo a extremo;
  - latencias P50 y P95;
  - IC95 por bootstrap.
- **Ablation completo del nivel A y nivel B con B3 y B4 FINAL:** `eval/reports/ABLATION.md`, que se regenera con `make ablation`.
- **Decisión del reranker** (ADR-004, revisión de la Fase 4): `bge-reranker-v2-m3` onnx-int8 por defecto (τ 0,1212) y MiniLM como perfil rápido. P1-10 no se adopta.

| | Recall@5 | MRR | AbstF1 capa 1 | CitR (B) | AbstF1 e2e (B) | Faith. (B) |
|---|---|---|---|---|---|---|
| Dense | 0,838 | 0,818 | — | pend. | pend. | pend. |
| Híbrido RRF | 0,875 | 0,825 | — | pend. | pend. | pend. |
| + MiniLM | 0,875 | 0,817 | 0,757 | 0,663 | 0,762 | 0,955 |
| **+ bge int8 (por defecto)** | **0,925** | **0,963** | **0,769** | **0,825** | **0,865** | 0,907 |
| + bge fp32 | 0,913 | 0,958 | 0,741 | pend. (B5) | pend. | pend. |

## 2. Tickets y evidencia del TDD
| Ticket | Contenido | Commits |
|---|---|---|
| T4.1 | Métricas, cargador, bootstrap y anti-leakage | 9982fd5 |
| T4.2 | 96 borradores y hojas de revisión | 13f942e |
| T4.3 | Dataset congelado (`eval/freeze.py`) | c21f2dc |
| T4.4 | Runner + RAGAS 0.4.4 | 1772d02 |
| T4.5 / T4.5b | Calibración de τ en logits por reranker | f78c247, aa428db (TDD con los tests en rojo revisados antes; un solo commit, porque la regla de dos commits se adoptó en 05ceba3) |
| — | τ congelado (`eval/config/tau.json`, aprobado por el usuario) | 4bcb40b |
| T4.6 | Variante P1-10 (ámbito RTS) | c7014a0 → 05978b3 |
| T4.7 | Nivel A y nivel B (B3, B4) | 0e8382f, b68dc97, be9dbc1, 3a9c1d4 |
| T4.7b | Juez Anthropic/Groq + `tau.json` por reranker | d9debfc → c6d31ed |
| T4.7c | Tope de salida propio del juez + `ragas_skipped` | 5c14825 → f7d36ed |
| T4.8a | Recuperación determinista | 8538a70 → 4bd4db8 |
| T4.8b | `json_validate_failed`, tope 3072 y fallos deterministas | 24cc623 → 84d2662 |
| T4.8c | Reranker por defecto bge onnx-int8 | d4b0ac5 → 2b36fb6 |
| T4.8d | `ABLATION.md` reproducible + `git_sha` | 95cbe07 → 6eb0a55 |

**Cambios autorizados en tests ya aprobados** (ninguno relaja aserciones; verificado por Neon):
- T4.7b: regla de proveedor+modelo en `test_eval.py`, y `chdir(tmp_path)` y tipos reales `anthropic.types.*` en `test_judge_anthropic.py`.
- T4.8a: `.hits` en `test_determinism.py` y `preserve_qdrant` en `conftest.py` (wiring), declarado en el commit.
- T4.8b: tope 2048 → 3072 en `test_providers.py` y `test_judge_max_tokens.py` (cambio de spec), `usage=None`, firma de `cache.make_key` y formato de `ruff`.
- T4.8c: dos tests que fijaban MiniLM como defecto (cambio de spec).
- T4.8d: solo formato de `ruff`.

## 3. Decisiones y ADR
- **ADR-004, revisión de la Fase 4:** reranker por defecto, SLO de la demo p50 ≤ 25 s / p95 ≤ 35 s y regla de recalibrar τ y volver a ejecutar `test` ante cualquier cambio de top-k, `max_length` o backend. Pre-revisión de Neon: `APROBADO CON CONDICIONES`.
- **ADR-003, revisión de la Fase 4:** juez Claude Haiku 5.5 como excepción solo de evaluación (< 1 $; el producto sigue a 0 €), regla de independencia proveedor+modelo, y fallos deterministas frente a transitorios.
- **AGENTS.md:** medium siempre, dos commits por ticket, ajustes del workflow y protocolo v2.1, que entra en vigor en la Fase 5.
- **Contratos (con autorización del usuario):** `EvalReport` con la regla de mismo proveedor y modelo, y `deterministic_generation_failures`.

## 4. Hallazgos técnicos relevantes
- **No determinismo de la recuperación:** se debía a empates de RRF truncados dentro de Qdrant. Se corrigió con un desempate en Python sobre 2 × `limit`, y el nivel A repetido dio 0 diferencias.
- **SyntaxError latente en la exportación ONNX desde T3.2,** cazado con TDD.
- **El límite real de Groq es por tokens al día (200k), no por peticiones,** lo que obliga a repartir la evaluación del nivel B entre varios días.

## 5. Comandos
- `make check`: 626 passed, ruff en verde.
- `make ablation`: regenera `ABLATION.md`.
- Evaluación:
  `docker compose run --rm ml uv run python -m eval.run --split test --mode <dense|hybrid|hybrid_rerank> --gate-signal max --top-k-candidates 10 --judge anthropic --min-interval-s 60 [--reranker-model … --reranker-backend … --tau-file eval/config/tau.json]`
- Calibración: `python -m eval.calibrate` (solo `calibration`).

## 6. Limitaciones conocidas
- **IC95 amplios** con 56 casos de test (unos 20 de abstención).
- **Latencia de bge INT8 en CPU gratuita** (~17–23 s). Se trabaja en la Fase 5: top-k, `max_length` 512 y UX por etapas.
- **Trazabilidad incompleta de los informes antiguos:**
  - los anteriores a T4.8d no tienen `git_sha` (ver commits de referencia en `ABLATION.md`);
  - el contrato no registra el backend del reranker.
- **B1, B2 y B5 pendientes de cuota.** Si B5 rompe el margen frente a int8, se reabre ADR-004.
