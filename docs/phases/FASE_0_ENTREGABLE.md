# Fase 0 — Entregable: Arquitectura y Contratos

- **Fecha:** 2026-11-30
- **Orquestador:** Opus 5.5 · **Implementadores:** Gemini 4 Hydrogen (T0.2), Haiku 5.5 (T0.1, T0.1b)
- **Run Orca:** `run_c0b2d86477dc`
- **Estado:** listo para auditoría de Gemini 4 Neon

## 1. Decisiones

### Tomadas por el usuario (consultadas)
| Decisión | Elección | Dónde |
| :--- | :--- | :--- |
| Circulares BdE del corpus | 2/2016 (supervisión y solvencia) + 4/2017 (solo Normas, sin anexos) + 1/2026 (CIR) | `docs/corpus/catalog.yaml`, ADR-001 |
| Idioma del corpus y del dataset | Español (versiones oficiales ES) | ADR-001 |
| Calibración de τ | Split estratificado `calibration` (~30 %) / `test` (~70 %); τ solo en calibración | ADR-003, `EvalSplit` |
| Idioma del proyecto | Todo en español salvo los identificadores de código | `MEMORY.md` |

### Tomadas por el Orquestador (detalle interno)
- Chunking por unidad estructural con límite de **400 tokens** (tokenizer bge-m3) y sub-chunks en límites de apartado.
- `UnitType.NORMA` para las circulares del BdE (usan "Norma", no "Artículo").
- Considerandos parseados pero **no indexados en v1**.
- Etiquetas gold a nivel de **artículo** (`article_id`), independientes del chunking.
- Dos modelos de generación: `LLMStructuredAnswer` (lo que emite el LLM) y `FinRAGResponse` (respuesta verificada).
- Puntuación del reranker normalizada con sigmoide a [0,1], para compararla con τ.
- Caché en disco del LLM para que la evaluación sea reproducible.
- Respuestas sin streaming en v1, para verificar antes de mostrar.
- Un único contenedor en HF Spaces sirve backend y frontend.

### Pendiente de confirmación del usuario
- **ADR-003 §3.4:** control de respaldo léxico (solapamiento ≥ θ) en el verificador post-LLM. No se implementa sin aprobación.

## 2. Catálogo del corpus (10 documentos)
| Norma | ID | Formato | ¿ID verificado? |
| :--- | :--- | :--- | :--- |
| Reglamento de IA (UE) 2024/1689 | `32024R1689` | EUR-Lex HTML | patrón CELEX, confirmar en T1.1 |
| DORA (UE) 2022/2554 | `32022R2554` | EUR-Lex HTML | patrón CELEX, confirmar en T1.1 |
| MiCA (UE) 2023/1114 | `32023R1114` | EUR-Lex HTML | patrón CELEX, confirmar en T1.1 |
| RTS DORA 2024/1774 (gestión del riesgo TIC) | `32024R1774` | EUR-Lex HTML | ELI confirmado; CELEX en T1.1 |
| RTS DORA 2024/1772 (clasificación de incidentes) | `32024R1772` | EUR-Lex HTML | ELI confirmado; CELEX en T1.1 |
| RTS DORA 2024/1773 (contratos TIC) | `32024R1773` | EUR-Lex HTML | ELI confirmado; CELEX en T1.1 |
| RTS MiCA 2025/305 (autorización de CASP) | `32025R0305` | EUR-Lex HTML | ✅ |
| Circular BdE 2/2016 | `BOE-A-2016-1238` | BOE XML consolidado | inferido; confirmar en T1.1 |
| Circular BdE 4/2017 | `BOE-A-2017-14334` | BOE XML consolidado | ✅ |
| Circular BdE 1/2026 (CIR) | `BOE-A-2026-22720` | BOE XML (diario) | ✅ |

Estrategia de parsing: ver la cabecera de `docs/corpus/catalog.yaml` y los tickets T1.2 y T1.3.

## 3. Archivos creados
```
pyproject.toml · uv.lock · .python-version · .gitignore · .env.example · Makefile
backend/src/finrag/__init__.py
backend/src/finrag/contracts/{__init__,legal,retrieval,generation,eval}.py
backend/tests/{__init__,conftest,test_smoke}.py
backend/tests/contracts/{__init__,factories,test_legal,test_retrieval,test_generation,test_eval,test_catalog}.py
eval/{__init__.py,README.md,datasets/.gitkeep} · frontend/README.md · data/{raw,processed}/.gitkeep
docs/corpus/catalog.yaml
docs/adr/ADR-001-stack-rag-coste-cero.md
docs/adr/ADR-002-ui-split-screen-y-api.md
docs/adr/ADR-003-citas-abstencion-y-evaluacion.md
docs/phases/FASE_0_ENTREGABLE.md · docs/phases/FASE_1_PLAN_TICKETS.md
```

## 4. Contratos Pydantic v2 (invariantes clave)
Todos usan `frozen=True` y `extra="forbid"`.

| Contrato | Invariantes que se validan |
| :--- | :--- |
| `LegalDocument` | doc_id CELEX ⇔ `eurlex_html`; doc_id BOE ⇔ `boe_xml` |
| `LegalChunk` | `chunk_id = {doc_id}:{unit_id}:{sub}` determinista; `article_id = {norma}:{unit_id}`; `content_hash = sha256(text)`; `sub_chunk_index < total`; `articulo` obligatorio en artículos y normas; textos opcionales no vacíos; `citation_label` → `DORA · Art. 19.4` |
| `RetrievedChunk` | puntuación densa o dispersa obligatoria; `rerank_score ∈ [0,1]`; `citation_id` con formato `C\d{1,2}` |
| `RetrievalTrace` | `len(final) ≤ top_k_final`; `citation_id` únicos; en `hybrid_rerank` se exigen τ y el reranker, y `gate_passed ⇔ max_rerank_score ≥ τ` |
| `Claim` / `LLMStructuredAnswer` | toda afirmación tiene ≥ 1 cita; `answered` ⇒ ≥ 1 afirmación; JSON Schema estricto |
| `VerificationResult` | `passed ⇔ sin errores` |
| `FinRAGResponse` | `answered` ⇒ gate superado + verificación superada + citas ⊆ resueltas ⊆ recuperadas. `abstained` ⇒ lleva motivo y no lleva claims ni citas. En capa 1 `verification=None` (no se llama al LLM); en capa 2 la verificación consta como fallida |
| `EvalCase` | si espera respuesta ⇒ lleva gold y respuesta de referencia. Si espera abstención ⇒ sin gold. `out_of_corpus` ⇒ abstención. `multi_norma` ⇒ ≥ 2 normas. Lleva `split` |
| `EvalReport` | `n_cases = len(per_case)`; `hybrid_rerank` registra τ; métricas en [0,1]; `p95 ≥ p50` |

## 5. Comandos ejecutados
```bash
git init -b main
uv sync --all-groups          # Haiku (T0.1)
uv add pyyaml                 # Hydrogen (T0.2)
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=finrag.contracts --cov-report=term-missing
```

## 6. Salida de los tests
Verificado por el Orquestador (2026-11-30), con Python 3.12.16:
```
$ uv run ruff check .            → All checks passed!
$ uv run ruff format --check .   → 27 files already formatted
$ uv run pytest --cov=finrag.contracts --cov-report=term-missing
Name                                         Stmts   Miss  Cover
backend/src/finrag/contracts/__init__.py         5      0   100%
backend/src/finrag/contracts/eval.py           102      0   100%
backend/src/finrag/contracts/generation.py      88      0   100%
backend/src/finrag/contracts/legal.py          104      0   100%
backend/src/finrag/contracts/retrieval.py       71      0   100%
TOTAL                                          370      0   100%
86 passed in 0.88s
```
Los tests no usan red. `test_catalog.py` valida los 10 documentos del catálogo contra `LegalDocument`.
Hallazgos de Hydrogen sobre los contratos (aplicados por el Orquestador y cubiertos con tests):
(1) `citation_verification_failed` exige una verificación fallida; (2) los textos opcionales y `query` rechazan "" y "   ".

## 7. Trade-offs y riesgos conocidos
- **Free tiers de LLM:** límites de RPM/RPD cambiantes → caché, fallback Groq/OpenRouter y backoff (Fase 3).
- **Latencia en CPU (HF Spaces):** bge-m3 y el reranker pueden llevar el P95 a varios segundos; se medirá y documentará.
- **Circular 4/2017 sin anexos:** el sistema no responde preguntas sobre plantillas de estados financieros concretos.
- **Tamaño del dataset (70 casos):** el split test (~49 casos) da intervalos amplios; se reportará con bootstrap.
- **IDs a confirmar:** 7 de 10 están pendientes de verificación automática en T1.1 (título descargado = norma esperada).
- **Gate sobre el máximo del reranker:** puede sobre-abstenerse en preguntas multi-norma; el ablation lo hará visible.

## 8. Siguiente fase
Plan detallado: `docs/phases/FASE_1_PLAN_TICKETS.md` (7 tickets, Hydrogen y Haiku). Bloqueado hasta el veredicto de la auditoría.
