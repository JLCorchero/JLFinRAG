# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-12-01
- **Fase activa:** Fase 3 **EN CURSO** · rama `fase-3-generation` (subida, último commit 1f09f4f) · ADR-004 aceptado (reranker MiniLM fp32 por defecto) · plan `FASE_3_PLAN_TICKETS.md` rev. 2 (D1 híbrido google-genai + openai, D3, D6 aprobadas) · **T3.3–T3.7 integrados** (proveedores con fallback, prompt v1 y caché, verificador, FinRAGEngine, CLI `ask` y huecos del contrato de citas cerrados; 490 tests) → **pendiente:** el usuario añade `GEMINI_API_KEY`/`OPENROUTER_API_KEY` (y `GROQ_API_KEY` si consigue entrar en Groq) en `.env` → humo real `test_e2e_real.py` + `make ask` (τ=0,1 no calibrado) → T3.8: `FASE_3_ENTREGABLE.md`, auditoría de cierre de Neon vía Terminal 2 y actualizar §3/§4 de MEMORY.md (reranker ADR-004, P1-9 cerrado)
- **Rama / Worktree principal:** `main` (Fases 0, 1 y 2 mergeadas y subidas) · Remoto: `github.com/JLCorchero/JLFinRAG` (privado) · Run Orca: `run_c0b2d86477dc`
- **Equipo activo (definitivo, AGENTS.md §2):** Orquestador: `Opus 5.5` · Implementador: `Gemini 4 Hydrogen` (`antigravity`, `gemini-4-hydrogen-medium`; `high` solo justificado) · Soporte: `Haiku 5.5` (`claude`, `claude-haiku-5-5`) · Auditoría: `Gemini 4 Neon` (`antigravity`, `gemini-4-neon-high`)
- **Última auditoría (Gemini 4 Neon):** Fase 2 `APROBADO CON CONDICIONES` (0 P0, 11 P1, 5 P2) → 10 `aplicable-directo` aplicados por Hydrogen en el bucle directo, 3 escalados y decididos (`FASE_2_ENTREGABLE.md` §7, `docs/phases/audits/FASE_2_auditoria.md`)
- **Bloqueantes (`P0`) abiertos:** Ninguno
- **Siguiente acción exacta (para retomar):**
  0. Decisiones del usuario (2026-12-01): T3.0 compara FlagReranker / transformers directo / ONNX INT8 × 20/10 candidatos (onnxruntime + optimum autorizados, solo Linux); la latencia realista se mide en **GitHub Actions** (workflow `bench-reranker.yml`, tags `bench-*`, `--threads 2`). Doble *forward* de FlagReranker **confirmado** en el código (bucle de sondeo de batch).
  1. Fase 3: el Orquestador redacta el **ADR del reranker** antes del plan de tickets (P1-9): verificar con una medición el doble *forward* de `FlagEmbedding` 1.4.2, medir en hardware equivalente a HF Spaces (Space temporal o runner Linux) y comparar `FlagReranker` con `transformers` directo / ONNX INT8 / menos candidatos. Consultar al usuario antes de cambiar D3.
  2. Después, `docs/phases/FASE_3_PLAN_TICKETS.md` (LLM intercambiable, gate τ, JSON estricto, verificador de citas).
- **Candidatos de alcance (no aprobados):** `finrag-mcp`, un servidor MCP sobre el core ya evaluado (Fase 5/6). Requiere un ADR propio y la aprobación del usuario. Nunca MCP dentro del pipeline RAG (rompería el determinismo).

---

## 2. Reglas de Trabajo Acordadas con el Usuario
- **Idioma:** todo en español (docstrings, comentarios, mensajes de error, commits, README, ADRs, docs e informes de workers) **salvo los identificadores de código**, que van en inglés. Los campos de dominio que ya están en español (`norma`, `articulo`, `apartado`, `fecha_vigencia`) se mantienen.
- **Consultar siempre** antes de decisiones críticas (corpus, modelos, umbrales, métricas, arquitectura, servicios) o de cualquier desviación respecto a `AGENTS.md` o a lo acordado.
- Los workers no hacen commit; integra y commitea el Orquestador.
- **Auditoría con bucle directo** Neon → Hydrogen (AGENTS.md §3.4) bajo **rutas protegidas** (§3.1); Opus revisa `git diff --stat` y el diff final antes de commitear. Desde la Fase 5, añadir los endpoints FastAPI a las rutas protegidas.
- `docs/DIARIO_TECNICO.md` es **personal**: solo en local, en `.gitignore`, nunca se publica.

---

## 3. Invariantes Activos
- **Coste:** 0 € estricto (sin tarjeta de crédito).
- **Corpus:** 10 documentos oficiales (733 unidades → 1.688 chunks ≤ 400 tokens) en **español**, en versión consolidada vigente si existe (`docs/corpus/catalog.yaml`): AI Act, DORA, MiCA, RTS DORA 2024/1772, 1773 y 1774, RTS MiCA 2025/305 y Circulares BdE 2/2016, 5/2012 (transparencia, sustituye a la 4/2017) y 1/2026. Fuente UE: Cellar + SPARQL (EUR-Lex bloquea con WAF).
- **Pipeline RAG:** chunking por artículo/Norma (≤ 400 tokens) → Qdrant híbrido (Dense + Sparse RRF, top-20) → `bge-reranker-v2-m3` (top-5) → gate τ + LLM free tier (`temperature=0`, JSON estricto) → verificador determinista de citas.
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
| Reranker | `BAAI/bge-reranker-v2-m3` (sigmoide a [0,1]), `max_length` 640, sobre `embedding_text`; implementación en revisión (P1-9) | `ADR-001` |
| LLM | Gemini 3.8 Flash (AI Studio Free) → Groq → OpenRouter `:free`, con caché en disco | `ADR-001` |
| Frontend | Vite + React + TS + Tailwind + shadcn/ui; tipos generados desde OpenAPI; sin streaming en v1 | `ADR-002` |
| API | `POST /api/query`, `GET /api/health`, `GET /api/eval/summary` | `ADR-002` |
| Deploy | Un contenedor en HF Spaces (backend + estáticos) + Qdrant Cloud Free | `ADR-002` |
| Citas / Abstención | Gate τ pre-LLM + verificador post-LLM estructural (JSON, citas existentes = chunk recuperado, claims con cita, answer derivado). Sin θ léxico en v1 | `ADR-003` |
| Evaluación | Recall@5, MRR, NDCG@5, RAGAS (juez Groq ≠ generador), Citation P/R, Abstention F1, P50/P95 | `ADR-003` |
| Observabilidad | Arize Phoenix (local) | `ADR-001` |

---

## 5. Progreso por Fases y Auditorías
| Fase | Descripción | Estado | Auditoría Gemini 4 Neon | Entregable |
| :--- | :--- | :--- | :--- | :--- |
| Fase 0 | Arquitectura, Monorepo y Contratos Pydantic | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_0_ENTREGABLE.md` |
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_1_ENTREGABLE.md` |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_2_ENTREGABLE.md` |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `PENDIENTE` | `PENDIENTE` | — |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `PENDIENTE` | `PENDIENTE` | — |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0 € + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
*(Eliminar cada ítem cuando esté resuelto, probado y verificado)*
- **`P0` (Bloqueantes):** ninguno
- **`P1` decididos, pendientes de ejecutar:**
  - **P1-9 (Fase 3, primero):** latencia del reranker ~57 s p50 con 2 hilos en la máquina de desarrollo (presupuesto 8 s) → ADR del reranker antes de calibrar τ y del ablation.
  - **P1-10 (Fase 4):** los RTS pierden el ámbito del reglamento en `embedding_text` (smoke-7) → variante de ablation con ADR y cambio en `contracts/legal.py`; el anti-leakage cruza también la similitud con `smoke_queries.yaml`.
  - **P1-11 (Fase 4):** reranker saturado cerca de 1 → analizar logits y *temperature scaling* σ(z/T) solo en `calibration`; descartado el margen 1.º–k-ésimo.
- **Backlog (P2 opcionales Fase 2):** inconsistencias menores del entregable; Dockerfile no-root + `revision` de HF fijada (Fase 6); detección temprana de `chunk_id` duplicados.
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
make check          # ruff + format + pytest sin red, pesos ni servidor (388 passed, 6 deselected)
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
# Frontend (Fase 5):  cd frontend && npm run build
# Evaluación (Fase 4): uv run python -m eval.run
```
