# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-12-01
- **Fase activa:** Fase 3 **CERRADA** (mergeada en `main`) · Fase 4 por planificar · resumen Fase 3: · rama `fase-3-generation` · T3.0–T3.7b integrados (reranker ADR-004, proveedores LLM con fallback, prompt v1 y caché, verificador de citas, `FinRAGEngine`, CLI `ask`) · humo real extremo a extremo 5/5 correcto (5–9 s en caliente en el Mac) · auditoría de cierre de Neon `APROBADO CON CONDICIONES` (0 P0) → bucle directo aplicado (504 tests)
- **Rama / Worktree principal:** `main` (Fases 0–3 mergeadas y subidas) · Remoto: `github.com/JLCorchero/JLFinRAG` (privado) · Run Orca: `run_c0b2d86477dc`
- **Equipo activo (definitivo, AGENTS.md §2):** Orquestador: `Opus 5.5` · Implementador: `Gemini 4 Hydrogen` (`antigravity`, `gemini-4-hydrogen-medium`; nunca `high`) · Soporte: `Haiku 5.5` (`claude`, `claude-haiku-5-5`) · Auditoría: `Gemini 4 Neon` (`antigravity`, `gemini-4-neon-medium`; nunca `high`; verifica el TDD en el cierre)
- **Última auditoría (Gemini 4 Neon):** Fase 3 `APROBADO CON CONDICIONES` (0 P0, 8 P1, 4 P2): P1-1, P1-8 y P2-4 resueltos por el Orquestador; P1-6 (contrato) autorizado por el usuario; el resto aplicado por Hydrogen en el bucle directo (`docs/phases/audits/FASE_3_auditoria.md`)
- **Bloqueantes (`P0`) abiertos:** Ninguno
- **Siguiente acción exacta (para retomar):**
  1. Fase 4: plan de tickets (dataset dorado de 80 casos, calibración de τ en logits sobre MiniLM, ablation dense/hybrid/hybrid_rerank y del reranker según ADR-004 §4, P1-10, P1-11). **Decidir el juez RAGAS** (ADR-003 exige juez ≠ generador; ahora el generador primario es Groq). Pre-revisión de Neon vía Terminal 2.
- **Candidatos de alcance (no aprobados):** `finrag-mcp`, un servidor MCP sobre el core ya evaluado (Fase 5/6). Requiere un ADR propio y la aprobación del usuario. Nunca MCP dentro del pipeline RAG (rompería el determinismo).

---

## 2. Reglas de Trabajo Acordadas con el Usuario
- **Idioma:** todo en español (docstrings, comentarios, mensajes de error, commits, README, ADRs, docs e informes de workers) **salvo los identificadores de código**, que van en inglés. Los campos de dominio que ya están en español (`norma`, `articulo`, `apartado`, `fecha_vigencia`) se mantienen.
- **Consultar siempre** antes de decisiones críticas (corpus, modelos, umbrales, métricas, arquitectura, servicios) o de cualquier desviación respecto a `AGENTS.md` o a lo acordado.
- Los workers no hacen commit; integra y commitea el Orquestador.
- **SDD + TDD desde T4.5** (decisión del usuario, 2026-12-02): cada ticket entrega primero los tests derivados de los criterios de aceptación, ejecutados y en rojo, y después la implementación; el Orquestador revisa primero los tests (AGENTS.md §3.2).
- **Auditoría con bucle directo** Neon → Hydrogen (AGENTS.md §3.4) bajo **rutas protegidas** (§3.1); Opus revisa `git diff --stat` y el diff final antes de commitear. Desde la Fase 5, añadir los endpoints FastAPI a las rutas protegidas.
- `docs/DIARIO_TECNICO.md` es **personal**: solo en local, en `.gitignore`, nunca se publica.

---

## 3. Invariantes Activos
- **Coste:** 0 € estricto (sin tarjeta de crédito).
- **Corpus:** 10 documentos oficiales (733 unidades → 1.688 chunks ≤ 400 tokens) en **español**, en versión consolidada vigente si existe (`docs/corpus/catalog.yaml`): AI Act, DORA, MiCA, RTS DORA 2024/1772, 1773 y 1774, RTS MiCA 2025/305 y Circulares BdE 2/2016, 5/2012 (transparencia, sustituye a la 4/2017) y 1/2026. Fuente UE: Cellar + SPARQL (EUR-Lex bloquea con WAF).
- **Pipeline RAG:** chunking por artículo/Norma (≤ 400 tokens) → Qdrant híbrido (Dense + Sparse RRF, top-20) → reranker cross-encoder (por defecto `mmarco-mMiniLMv2-L12-H384-v1` fp32, ADR-004; top-5) → gate τ + LLM free tier (Groq → Gemini → OpenRouter) (`temperature=0`, JSON estricto) → verificador determinista de citas.
- **Evaluación:** 80 casos (32/20/16/12), split estratificado 24 `calibration` (τ solo con casos no adversariales) / 56 `test` (para reportar métricas, con IC95 bootstrap).
- **Respuesta:** el LLM devuelve solo `status` + `claims` (desviación de AGENTS.md §1.4 aprobada por el usuario, ADR-003); `answer` se deriva de los claims verificados (`normalize_claim` → `render_answer`).
- **Corpus congelado:** `docs/corpus/manifest.lock.json` (sha256 por documento; `make ingest` falla si un texto oficial cambia).
- **UI:** React (Vite) + TS + Tailwind + shadcn/ui (Split-Screen + Inspector de Evidencia). Sin Streamlit.

---

## 4. Stack y Decisiones Cerradas (ADRs)
| Componente | Decisión Oficial | ADR |
| :--- | :--- | :--- |
| Backend | Python 3.12+ (`uv`), FastAPI, Pydantic v2, ruff, pytest | `ADR-001` |
| Vector DB | Qdrant v1.20.2 (Docker local / Cloud Free 1 GB), `dense` + `sparse`, RRF nativo k=60, búsqueda exacta, colecciones versionadas + alias `finrag_chunks` | `ADR-001` |
| Embeddings | `BAAI/bge-m3` (Dense 1024 + Sparse) | `ADR-001` |
| Reranker | Por defecto provisional `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (transformers fp32, top-20, lote 2, 512 tokens, ~5 s en 2 vCPU); perfil de calidad `bge-reranker-v2-m3` onnx-int8; decisión final por ablation (Fase 4, umbrales de reversibilidad); SLO demo p50 ≤ 9 s / p95 ≤ 12 s | `ADR-004` |
| LLM | Groq (`openai/gpt-oss-20b`) → Gemini 3.8 Flash → OpenRouter (`ernie-5.5-flash-preview:free`); SDK `openai` + `google-genai` sin reintentos internos; timeout 10 s; caché en disco; traza `GenerationTrace` | `ADR-001` (rev. Fase 3) |
| Frontend | Vite + React + TS + Tailwind + shadcn/ui; tipos generados desde OpenAPI; sin streaming en v1 | `ADR-002` |
| API | `POST /api/query`, `GET /api/health`, `GET /api/eval/summary` | `ADR-002` |
| Deploy | Un contenedor en HF Spaces (backend + estáticos) + Qdrant Cloud Free | `ADR-002` |
| Citas / Abstención | Gate τ pre-LLM + verificador post-LLM estructural (JSON, citas existentes = chunk recuperado, claims con cita, answer derivado). Sin θ léxico en v1 | `ADR-003` |
| Evaluación | Recall@5, MRR, NDCG@5, RAGAS (juez ≠ generador: a decidir en la Fase 4, el generador primario es Groq), Citation P/R, Abstention F1, P50/P95 | `ADR-003` |
| Observabilidad | Arize Phoenix (local) | `ADR-001` |

---

## 5. Progreso por Fases y Auditorías
| Fase | Descripción | Estado | Auditoría Gemini 4 Neon | Entregable |
| :--- | :--- | :--- | :--- | :--- |
| Fase 0 | Arquitectura, Monorepo y Contratos Pydantic | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_0_ENTREGABLE.md` |
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_1_ENTREGABLE.md` |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_2_ENTREGABLE.md` |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_3_ENTREGABLE.md` |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `PENDIENTE` | `PENDIENTE` | — |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0 € + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
*(Eliminar cada ítem cuando esté resuelto, probado y verificado)*
- **`P0` (Bloqueantes):** ninguno
- **`P1` decididos, pendientes de ejecutar:**
  - **P1-10 (Fase 4):** los RTS pierden el ámbito del reglamento en `embedding_text` (smoke-7) → variante de ablation con ADR y cambio en `contracts/legal.py`; el anti-leakage cruza también la similitud con `smoke_queries.yaml`.
  - **P1-11 (Fase 4):** reranker saturado cerca de 1 → analizar logits y *temperature scaling* σ(z/T) solo en `calibration`; descartado el margen 1.º–k-ésimo.
- **Backlog (P2 opcionales Fase 2):** inconsistencias menores del entregable; Dockerfile no-root (Fase 6; la `revision` de HF ya se puede fijar con `RERANKER_REVISION`); detección temprana de `chunk_id` duplicados.
- **Pendiente de observabilidad (Fase 5):** distinguir en Phoenix los fallos internos del verificador, que hoy se degradan a `provider_error` (pregunta de desafío 3 de la auditoría de la Fase 3).
- **Deuda conocida:** DORA indexado en versión original (Cellar no sirve su consolidado); 9 fórmulas en imagen del BOE no citables; Mac de desarrollo Intel (modelos solo en el contenedor `ml`, D10).

---

## 7. Métricas del Sistema (Ablation Study — Fase 4+)
| Configuración | Recall@5 | MRR | Faithfulness | Citation Prec. | Abstention F1 | Latencia P95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Dense solo | — | — | — | — | — | — |
| Híbrido (Dense + Sparse RRF) | — | — | — | — | — | — |
| Híbrido + Reranker (`τ=TBD`) | — | — | — | — | — | — |

---

## 8. Comandos Rápidos de Verificación
```bash
make install        # uv sync --all-groups
make check          # ruff + format + pytest sin red, pesos ni servidor (491 passed, 12 deselected)
uv run pytest -m corpus -o addopts="-q --strict-markers"   # integridad del corpus real (12)
uv run pytest --cov=finrag.contracts --cov-report=term-missing
make ingest         # descarga + parseo + chunking → data/processed/chunks.jsonl (sha256 3388ebdb…)
make ingest-parse   # solo parseo/chunking offline
# Fase 2 (retrieval): modelos en el contenedor ml (D10)
make qdrant-up && curl -s localhost:6333/healthz        # Qdrant v1.20.2
make ml-build && make index                            # 1.ª vez ~43 min; luego reutiliza la caché
make test-models                                       # embedder y reranker reales (contenedor)
make test-smoke                                        # humo real sobre el corpus (7/8)
uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"
docker compose run --rm ml uv run python -m finrag.retrieval search "<consulta>" --mode hybrid_rerank --tau 0.0
# Fase 3 (generación): claves en .env (GROQ_API_KEY, GOOGLE_API_KEY, OPENROUTER_API_KEY)
make ask Q="¿Qué exige DORA sobre copias de seguridad?" TAU=0.1   # τ NO calibrado
docker compose run --rm ml uv run pytest backend/tests/generation/test_e2e_real.py -m "network and models and corpus and qdrant" -o addopts="-q --strict-markers -s"
git tag bench-<id> && git push origin bench-<id>       # benchmark del reranker en GitHub Actions (bench-minilm-* = solo MiniLM)
# Frontend (Fase 5):  cd frontend && npm run build
# Evaluación (Fase 4): uv run python -m eval.run
```
