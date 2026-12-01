# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-12-01
- **Fase activa:** Fase 2 **EN CIERRE** · rama `fase-2-retrieval` · plan `docs/phases/FASE_2_PLAN_TICKETS.md` rev. 3.1 · T2.1–T2.8 integrados (371 tests); índice real `finrag_chunks` (1.523 puntos); humo real 7/8
- **Rama / Worktree principal:** `main` (Fases 0 y 1 mergeadas y subidas) · Remoto: `github.com/JLCorchero/JLFinRAG` (privado) · Run Orca: `run_c0b2d86477dc`
- **Equipo activo (definitivo, AGENTS.md §2):** Orquestador: `Opus 5.5` · Implementador: `Gemini 4 Hydrogen` (`antigravity`, `gemini-4-hydrogen-medium`; `high` solo justificado) · Soporte: `Haiku 5.5` (`claude`, `claude-haiku-5-5`) · Auditoría: `Gemini 4 Neon` (`antigravity`, `gemini-4-neon-high`)
- **Última auditoría (Gemini 4 Neon):** Fase 1 `APROBADO CON CONDICIONES` (0 P0) → condiciones integradas en T1.8 (`FASE_1_ENTREGABLE.md` §8). Worker de auditoría a reutilizar: `ctx_8308fe28c74b` (con Context7)
- **Bloqueantes (`P0`) abiertos:** Ninguno
- **Siguiente acción exacta (para retomar):**
  1. Anotar los números de `bench` (4 y 2 hilos, 512 y 640) e investigar smoke-7 (`MICA_RTS_CASP_AUTH:art-6`, falla en los 3 modos).
  2. T2.9 (docs, Haiku) → `FASE_2_ENTREGABLE.md` + revisión de ADR-001 (D1–D10).
  3. Auditoría de cierre con el **bucle directo** nuevo (AGENTS.md §3.4): Neon → Hydrogen → informe a Opus.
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
| Vector DB | Qdrant (Docker local / Cloud Free 1 GB), vectores `dense` + `sparse`, RRF | `ADR-001` |
| Embeddings | `BAAI/bge-m3` (Dense 1024 + Sparse) | `ADR-001` |
| Reranker | `BAAI/bge-reranker-v2-m3` (puntuación con sigmoide a [0,1]) | `ADR-001` |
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
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `EN CURSO` | Plan: `APROBADO CON CONDICIONES` (integradas) | — |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `PENDIENTE` | `PENDIENTE` | — |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `PENDIENTE` | `PENDIENTE` | — |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0 € + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
*(Eliminar cada ítem cuando esté resuelto, probado y verificado)*
- **`P0` (Bloqueantes):** ninguno
- **`P1` (Mejoras de alto impacto):** ninguno abierto (Fases 0 y 1 integradas). Para la Fase 2: normalizar el filtro `articulo` (P2-3) y reindexar con colección versionada + alias (blue-green)
- **Deuda conocida:** DORA indexado en versión original (Cellar no sirve su consolidado); 9 fórmulas en imagen del BOE no citables.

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
make check          # ruff check + ruff format --check + pytest (sin red, pesos ni servidor)
uv run pytest -m corpus -o addopts="-q --strict-markers"   # integridad del corpus real (12)
uv run pytest --cov=finrag.contracts --cov-report=term-missing
make ingest         # descarga + parseo + chunking → data/processed/chunks.jsonl (sha256 3388ebdb…)
make ingest-parse   # solo parseo/chunking offline
make check          # ahora 371 passed, 6 deselected (Mac, sin Docker)
# Fase 2 (retrieval): modelos en el contenedor ml (D10)
make qdrant-up && curl -s localhost:6333/healthz        # Qdrant v1.20.2
make ml-build && make index                            # 1.ª vez ~43 min; luego reutiliza la caché
make test-models                                       # embedder y reranker reales (contenedor)
docker compose run --rm ml uv run pytest backend/tests/retrieval/test_smoke_real.py -m "models and corpus" -o addopts="-q --strict-markers -s"   # humo 7/8
uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"
docker compose run --rm ml uv run python -m finrag.retrieval search "<consulta>" --mode hybrid_rerank --tau 0.0
# Frontend (Fase 5):  cd frontend && npm run build
# Evaluación (Fase 4): uv run python -m eval.run
```
