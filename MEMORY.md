# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-11-30
- **Fase activa:** Fase 0 **CERRADA** · Fase 1 lista para arrancar (pendiente del OK del usuario)
- **Rama / Worktree principal:** `main` · Run Orca: `run_c0b2d86477dc`
- **Equipo activo:** Orquestador: `Opus 5.5` · Implementador: `Gemini 4 Hydrogen` (`antigravity`, `gemini-4-hydrogen-high`) · Repetitivas: `Haiku 5.5` (`claude`, `claude-haiku-5-5`) · Auditoría: `Gemini 4 Neon` (`antigravity`, `gemini-4-neon-high`)
- **Última auditoría (Gemini 4 Neon):** re-auditoría de Fase 0 = `APROBADO CON CONDICIONES` (0 P0); condiciones integradas (`FASE_0_ENTREGABLE.md` §10)
- **Bloqueantes (`P0`) abiertos:** Ninguno
- **Siguiente acción exacta (para retomar):**
  1. Con el OK del usuario, abrir la Fase 1 con `docs/phases/FASE_1_PLAN_TICKETS.md` (T1.1 → T1.5 → T1.2/T1.3 → T1.4 → T1.6 → T1.7).

---

## 2. Reglas de Trabajo Acordadas con el Usuario
- **Idioma:** todo en español (docstrings, comentarios, mensajes de error, commits, README, ADRs, docs e informes de workers) **salvo los identificadores de código**, que van en inglés. Los campos de dominio que ya están en español (`norma`, `articulo`, `apartado`, `fecha_vigencia`) se mantienen.
- **Consultar siempre** antes de decisiones críticas (corpus, modelos, umbrales, métricas, arquitectura, servicios) o de cualquier desviación respecto a `AGENTS.md` o a lo acordado.
- Los workers no hacen commit; integra y commitea el Orquestador.
- `docs/DIARIO_TECNICO.md` es **personal**: solo en local, en `.gitignore`, nunca se publica.

---

## 3. Invariantes Activos
- **Coste:** 0 € estricto (sin tarjeta de crédito).
- **Corpus:** 10 documentos oficiales en **español**, en versión consolidada vigente si existe (`docs/corpus/catalog.yaml`): AI Act, DORA, MiCA, RTS DORA 2024/1772, 1773 y 1774, RTS MiCA 2025/305 y Circulares BdE 2/2016, 5/2012 (transparencia, sustituye a la 4/2017) y 1/2026. Fuente UE: Cellar + SPARQL (EUR-Lex bloquea con WAF).
- **Pipeline RAG:** chunking por artículo/Norma (≤ 400 tokens) → Qdrant híbrido (Dense + Sparse RRF, top-20) → `bge-reranker-v2-m3` (top-5) → gate τ + LLM free tier (`temperature=0`, JSON estricto) → verificador determinista de citas.
- **Evaluación:** 80 casos (32/20/16/12), split estratificado 24 `calibration` (τ solo con casos no adversariales) / 56 `test` (para reportar métricas, con IC95 bootstrap).
- **Respuesta:** el LLM devuelve solo `status` + `claims` (desviación de AGENTS.md §1.4 aprobada por el usuario, ADR-003); `answer` se deriva de los claims verificados (`normalize_claim` → `render_answer`).
- **Corpus congelado:** `docs/corpus/manifest.lock.json` (sha256 por documento, se crea en T1.1).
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
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `PLANIFICADA` | `PENDIENTE` | `docs/phases/FASE_1_PLAN_TICKETS.md` |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `PENDIENTE` | `PENDIENTE` | — |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `PENDIENTE` | `PENDIENTE` | — |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `PENDIENTE` | `PENDIENTE` | — |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0 € + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
*(Eliminar cada ítem cuando esté resuelto, probado y verificado)*
- **`P0` (Bloqueantes):** ninguno
- **`P1` (Mejoras de alto impacto):** todos integrados; P1-3, P1-6 y P1-N4 se ejecutan en los tickets T1.1, T1.5 y T1.6 (ya especificados en el plan)
- **Deuda conocida:** 7 de los 10 IDs del catálogo están pendientes de verificación automática en T1.1.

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
make check          # ruff check + ruff format --check + pytest  (Fase 0: 128 tests, 100 % de cobertura en contracts)
uv run pytest --cov=finrag.contracts --cov-report=term-missing
# Ingesta (Fase 1):   make ingest
# Frontend (Fase 5):  cd frontend && npm run build
# Evaluación (Fase 4): uv run python -m eval.run
```
