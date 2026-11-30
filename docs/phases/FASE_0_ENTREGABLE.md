# Fase 0 — Entregable: Arquitectura y Contratos

- **Fecha:** 2026-11-30
- **Orquestador:** Opus 5.5 · **Implementadores:** Gemini 4 Hydrogen (T0.2), Haiku 5.5 (T0.1, T0.1b)
- **Run Orca:** `run_c0b2d86477dc`
- **Estado:** 1.ª auditoría `BLOQUEADO` → corregida (§9) → re-auditoría `APROBADO CON CONDICIONES` (0 P0) → condiciones integradas (§10) → **Fase 0 CERRADA**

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

### Tomadas por el usuario tras la 1.ª auditoría
| Decisión | Elección |
| :--- | :--- |
| Cierre del canal paralelo `answer`/`claims` (P0-1) | `answer` se deriva siempre de los claims verificados (`render_answer`) |
| Umbral léxico θ | Fuera de v1; capa 2 estrictamente estructural + RAGAS offline |
| Tamaño del dataset dorado | 80 casos (32/20/16/12), 24 calibration / 56 test |
| Fuente de los reglamentos UE (P1-6) | Versión consolidada de EUR-Lex si existe; si no, DOUE original |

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
backend/src/finrag/contracts/api.py   (QueryRequest, HealthResponse)
backend/tests/contracts/{__init__,factories,test_legal,test_retrieval,test_generation,test_eval,test_catalog,test_api}.py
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
| `RetrievedChunk` | puntuación densa o dispersa obligatoria; `rerank_score ∈ [0,1]`; `citation_id` con formato `C[1-9]\d?` (C1–C99) |
| `RetrievalTrace` | `len(final) ≤ top_k_final`; `citation_id` únicos; en `hybrid_rerank` se exigen τ y el reranker, y `gate_passed ⇔ max_rerank_score ≥ τ` |
| `LLMClaim` / `LLMStructuredAnswer` | salida del LLM: solo `status` + `claims` (sin `answer`); ≥ 1 cita por afirmación; `abstained` ⇒ sin claims; esquema estricto aplanado |
| `Claim` (verificado) | sin marcas `[C#]` en el texto y sin ids duplicados; se obtiene con `normalize_claim` |
| `QueryRequest` / `HealthResponse` | consulta ≤ 2000 caracteres; `ok` ⇒ Qdrant con puntos y proveedor LLM activo |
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
Verificado por el Orquestador tras corregir los hallazgos (2026-11-30, Python 3.12.16):
```
$ uv run ruff check .            → All checks passed!
$ uv run ruff format --check .   → 29 files already formatted
$ uv run pytest --cov=finrag.contracts --cov-report=term-missing
Name                                         Stmts   Miss  Cover
backend/src/finrag/contracts/__init__.py         6      0   100%
backend/src/finrag/contracts/api.py             25      0   100%
backend/src/finrag/contracts/eval.py           153      0   100%
backend/src/finrag/contracts/generation.py     147      0   100%
backend/src/finrag/contracts/legal.py          133      0   100%
backend/src/finrag/contracts/retrieval.py       94      0   100%
TOTAL                                          558      0   100%
126 passed in 1.63s
```
Tras la re-auditoría (§10): **128 passed, 619/619 sentencias (100 %)**, ruff limpio.
Los tests no usan red e incluyen un test de regresión por cada reproducción empírica del auditor.
Además, el Orquestador reprodujo a mano los ataques de P0-1 (`[C99]` inyectado en `answer`) y P0-2
(`max_rerank_score` falsificado): ambos se rechazan.

## 7. Trade-offs y riesgos conocidos
- **Free tiers de LLM:** límites de RPM/RPD cambiantes → caché, fallback Groq/OpenRouter y backoff (Fase 3).
- **Latencia en CPU (HF Spaces):** bge-m3 y el reranker pueden llevar el P95 a varios segundos; se medirá y documentará.
- **Circular 4/2017 sin anexos:** el sistema no responde preguntas sobre plantillas de estados financieros concretos.
- **Tamaño del dataset (80 casos):** el split test (56 casos) sigue dando intervalos amplios; se reporta IC95 bootstrap.
- **IDs a confirmar:** 7 de 10 están pendientes de verificación automática en T1.1 (título descargado = norma esperada).
- **Gate sobre el máximo del reranker:** en multi-norma, un solo fragmento muy relevante basta para pasar el gate; en el ablation se compara con la media del top-2.
- **Texto final compuesto por claims:** menos fluido que una redacción libre, a cambio de trazabilidad total.

## 8. Siguiente fase
Plan detallado: `docs/phases/FASE_1_PLAN_TICKETS.md` (7 tickets, Hydrogen y Haiku). Bloqueado hasta el veredicto de la auditoría.

## 9. Resolución de la 1.ª auditoría (Gemini 4 Neon: BLOQUEADO)
| ID | Resolución | Archivos | Evidencia |
| :--- | :--- | :--- | :--- |
| P0-1 | `answer == render_answer(claims)`. Las `Citation` coinciden exactamente con el chunk recuperado (id, texto, URL y etiqueta). `query` coincide con la de la traza. Capa 1 sin LLM y con `gate_passed=False`. Abstenciones con `ABSTENTION_MESSAGE`. `LLMStructuredAnswer` con `claims` obligatorio y vacío si abstiene | `generation.py`, ADR-003 §3 | tests de regresión en `test_generation.py` |
| P0-2 | `CitationId` empieza en `C1`. `max_rerank_score = max(rerank_score)` de `final`. `rerank_ms` obligatorio en `hybrid_rerank`. `final ⊆ candidates`, `top_k_final ≤ top_k_candidates`, sin chunks duplicados. En `dense`/`hybrid` no hay τ | `retrieval.py`, ADR-003 §1 | `test_retrieval.py` |
| P0-3 | `fecha_aplicacion` y `prefer_consolidated` en el catálogo y en `LegalDocument`. Regla de `fecha_vigencia`. Dos esquemas XML del BOE, indexando solo la última versión vigente. Cabecera `Accept: application/xml` | `catalog.yaml`, `legal.py`, ADR-001, plan F1 (T1.1, T1.3, T1.5) | `test_catalog.py` (`fecha_aplicacion ≥ publication_date`) |
| P1-1 | τ solo con `in_tau_calibration` (sin adversariales), CV de 5 folds, 80 casos, θ fuera de v1 | `eval.py`, ADR-003 §1/§3/§4 | `test_eval.py` |
| P1-2 | `text` siempre literal y `embedding_text` solo al indexar. `citation_label` como `@computed_field`, también re-validable. `unit_id` en kebab-case. Rango de `apartado` | `legal.py`, ADR-001, plan F1 (T1.4) | `test_legal.py` |
| P1-3 | Fixtures de los dos formatos de EUR-Lex, consolidado y BOE multi-versión/diario. Contigüidad UE frente a bis/ter del BdE. Marcador `corpus` registrado | plan F1 (T1.5, T1.6), `pyproject.toml` | — (Fase 1) |
| P1-4 | `EvalCaseResult` con categoría, motivo y `max_rerank_score`. `EvalReport` con juez ≠ generador, `reranker_model` obligatorio en `hybrid_rerank`, `case_id` únicos e IC95. Gold validados contra `Norma`. Embeddings de RAGAS locales | `eval.py`, ADR-003 §5 | `test_eval.py` |
| P1-5 | Esquema estricto aplanado (`strict_json_schema`) con degradación a JSON mode. Plan de latencia en CPU (ONNX INT8, P95 ≤ 8 s). Reindexación en Qdrant Free. `QueryRequest`/`HealthResponse`. Modelo LLM unificado y `GROQ_MODEL`/`OPENROUTER_MODEL` | `generation.py`, `api.py`, ADR-001/002, `.env.example` | `test_generation.py`, `test_api.py` |
| P1-6 | Consolidado cuando exista (decisión del usuario). T1.1 valida título, número y órgano emisor | `catalog.yaml`, ADR-001, plan F1 (T1.1) | — (T1.1) |
| P2-1 | `LLM_DECLINED` con `verification=None`. Todos los textos vacíos o en blanco rechazados. Round-trip JSON de todos los contratos principales | `factories.py`, contratos | round-trip en tests |
| P2-2 | Catálogo y `pyproject` en español | `catalog.yaml`, `pyproject.toml` | — |
| P2-3 | `unit_type` del documento solo artículo o norma. `hash_text` con `strip()`. `allow_inf_nan=False` | `legal.py`, `retrieval.py`, `eval.py` | tests NaN/inf |

**Respuestas a las preguntas de desafío:**
1. *¿Canal único o doble campo?* Canal único: el `answer` del LLM se descarta y se deriva de los claims
   verificados. La UI pinta los claims con sus chips de cita.
2. *¿Gate en multi-norma y latencia?* En el ablation se compara `max` frente a la media del top-2 (ADR-003 §1).
   Latencia: lotes de 512 tokens → ONNX INT8 → `top_k_candidates=10` si no cae el Recall@5; objetivo P95 ≤ 8 s.
3. *¿Compensa θ?* No en v1 (decisión del usuario): capa 2 estructural + RAGAS Faithfulness offline; NLI ligero en v2.

## 10. Re-auditoría (Gemini 4 Neon: APROBADO CON CONDICIONES, 0 P0) y condiciones integradas
Estado de los hallazgos originales: P0-1 y P0-3 resueltos; P0-2 parcial (caso límite → P1-N1); los 6 P1 y
los 3 P2 resueltos.

| ID | Resolución | Evidencia |
| :--- | :--- | :--- |
| P1-N1 | `final=[]` en `hybrid_rerank` ⇒ `max_rerank_score=None` (el gate no puede pasar sin chunks) | `test_retrieval.py` |
| P1-N2 | `LLMClaim` permisivo → `normalize_claim` → `Claim` verificado sin marcas `[C#]` ni ids duplicados; una marca no listada ⇒ `citation_verification_failed` | `test_generation.py` |
| P1-N3 | `embedding_text` incluye siempre "Anexo III" y similares; numerales romanos en mayúsculas en `citation_label` | `test_legal.py` |
| P1-N4 | T1.1: resolución del consolidado vía `legal-content/ES/ALL/?uri=CELEX:{doc_id}` con fallback registrado; manifest con `tipo="consolidado"` también para el BOE consolidado; **lockfile** `docs/corpus/manifest.lock.json` | `FASE_1_PLAN_TICKETS.md` |
| P1-N5 | `HealthResponse` coherente (`ok` ⇒ puntos > 0 y LLM activo); `strict_json_schema(strip_validation_keywords=True)` | `test_api.py`, `test_generation.py` |
| P2-N1 | `"citation_label": null` rechazado (centinela) | `test_legal.py` |
| P2-N2 | Guarda juez ≠ generador sin distinguir mayúsculas; `judge_llm_model` obligatorio con RAGAS; sin τ en `dense`/`hybrid`; alias `CaseId`/`GoldArticleId` | `test_eval.py` |
| P2-N3 | ADR-002, este entregable y el plan de la Fase 1 alineados con el código | — |

**Respuestas a las preguntas de desafío de la re-auditoría:**
1. *¿Tokens del `answer` descartado?* **Decisión del usuario:** se quita `answer` del esquema del LLM
   (desviación de AGENTS.md §1.4 recogida en ADR-003 §2). El LLM devuelve solo `status` + `claims`.
2. *¿Reproducibilidad de los textos consolidados?* Lockfile `docs/corpus/manifest.lock.json` con sha256,
   versionado en Git; la ingesta falla si un texto cambia, hasta revisarlo a propósito (ADR-003 §6, T1.1).
3. *¿`strict_json_schema` ante proveedores estrictos?* Un único flag, `strip_validation_keywords`, por
   proveedor, más validación Pydantic completa al recibir la respuesta. Sin transformaciones a medida.
