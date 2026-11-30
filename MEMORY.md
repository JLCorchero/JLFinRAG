# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-11-30
- **Fase activa:** Fase 0 — Arquitectura y Contratos
- **Rama / Worktree principal:** `main`
- **Equipo activo:** Orquestador: `Opus 5.5` · Implementador: `Gemini 4 Hydrogen` · Repetitivas: `Haiku 5.5` · Auditoría estricta: `Gemini 4 Neon`
- **Última auditoría (Gemini 4 Neon):** `PENDIENTE`
- **Bloqueantes (`P0`) abiertos:** Ninguno
- **Siguiente acción exacta (para retomar):**
  1. Opus 5.5 ejecuta la Fase 0 y guarda el entregable en `docs/phases/FASE_0_ENTREGABLE.md`.
  2. Opus 5.5 despacha automáticamente la auditoría de Fase 0 a Gemini 4 Neon vía Orca.
  3. Integrar hallazgos `P0`/`P1`, actualizar este `MEMORY.md` y abrir Fase 1.

---

## 2. Invariantes Activos
- **Coste:** 0€ estricto (sin tarjeta de crédito).
- **Corpus:** 8–12 documentos oficiales (AI Act, DORA, MiCA, RTS clave, 2–3 Circulares BdE) preferiblemente desde HTML/XML oficial.
- **Pipeline RAG:** Chunking por artículo → Qdrant Híbrido (Dense + Sparse RRF) → `bge-reranker-v2-m3` → Gate `τ` + LLM Free Tier (`temperature=0`) → Verificador determinista de citas.
- **UI:** React (Vite) + TS + Tailwind + shadcn/ui (Split-Screen + Inspector de Evidencia). Sin Streamlit.

---

## 3. Stack y Decisiones Cerradas (ADRs)
| Componente | Decisión Oficial | ADR |
| :--- | :--- | :--- |
| Backend | Python 3.12+ (`uv`), FastAPI, Pydantic v2 | `ADR-001` *(pendiente)* |
| Vector DB | Qdrant (Docker local / Cloud Free 1GB) | `ADR-001` *(pendiente)* |
| Embeddings | `BAAI/bge-m3` (Dense + Sparse) | `ADR-001` *(pendiente)* |
| Reranker | `BAAI/bge-reranker-v2-m3` | `ADR-001` *(pendiente)* |
| LLM | Google AI Studio (Gemini Flash Free) + fallback Groq | `ADR-001` *(pendiente)* |
| Frontend | Vite + React + TypeScript + Tailwind + shadcn/ui | `ADR-002` *(pendiente)* |
| Evaluación | RAGAS + scripts propios (`Recall@5`, `MRR`, `Citation F1`, `Abstention F1`) | `ADR-003` *(pendiente)* |
| Observabilidad | Arize Phoenix (local) / Langfuse Free | `ADR-003` *(pendiente)* |

---

## 4. Progreso por Fases y Auditorías
| Fase | Descripción | Estado | Auditoría Gemini 4 Neon | Entregable |
| :--- | :--- | :--- | :--- | :--- |
| Fase 0 | Arquitectura, Monorepo y Contratos Pydantic | `EN CURSO` | `PENDIENTE` | `docs/phases/FASE_0_ENTREGABLE.md` |
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `PENDIENTE` | `PENDIENTE` | — |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `PENDIENTE` | `PENDIENTE` | — |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `PENDIENTE` | `PENDIENTE` | — |
| Fase 4 | Dataset Dorado (60–80) + Evaluación + Ablation Study | `PENDIENTE` | `PENDIENTE` | — |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0€ + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 5. Hallazgos Pendientes del Auditor (`P0` / `P1`)
*(Eliminar cada ítem cuando esté resuelto, probado y verificado)*
- **`P0` (Bloqueantes):** Ninguno
- **`P1` (Mejoras alto impacto):** Ninguno

---

## 6. Métricas del Sistema (Ablation Study — Fase 4+)
| Configuración | Recall@5 | MRR | Faithfulness | Citation Prec. | Abstention F1 | Latencia P95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Dense solo | — | — | — | — | — | — |
| Híbrido (Dense + Sparse RRF) | — | — | — | — | — | — |
| Híbrido + Reranker (`τ=TBD`) | — | — | — | — | — | — |

---

## 7. Comandos Rápidos de Verificación
```bash
# Backend (actualizar en Fase 0)
# uv run ruff check . && uv run pytest

# Frontend (actualizar en Fase 0)
# cd frontend && npm run build

# Evaluación (actualizar en Fase 4)
# uv run python -m eval.run
```
