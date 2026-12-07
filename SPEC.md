# SPEC.md — Índice vivo de la spec de FinRAG

> Índice de punteros (≤ 100 líneas). **Nunca copia valores mutables** (τ, modelos, métricas, esquemas):
> enlaza a su fuente. Ruta protegida: solo la editan Opus 5.5 y el usuario (AGENTS.md §3.1, §6.5).

## 1. Producto
Asistente RAG de cumplimiento normativo bancario con citas verificables y abstención real
("No lo sé"). Visión, requisitos e invariantes completos: `AGENTS.md` §1.

## 2. Invariantes vigentes (resumen; la fuente es AGENTS.md §1)
1. Producto en local a **0 €**. Excepciones: demo pública ≤ 15 €/mes con tope duro (ADR-006) y juez RAGAS offline (ADR-003).
2. Chunking estructural por artículo con jerarquía completa en metadatos (`contracts/legal.py`).
3. Búsqueda híbrida dense + sparse + RRF y reranker local intercambiable (ADR-001, ADR-004).
4. Abstención en doble capa: gate τ antes del LLM y verificador determinista de citas después (ADR-003).
5. La respuesta se construye solo con claims verificados; el campo `answer` se deriva de ellos.
6. Evaluación reproducible: dataset dorado + ablation desde manifiesto (`eval/`).
7. UI React + TS + Tailwind + shadcn/ui, split-screen con Inspector de Evidencia; prohibido Streamlit (ADR-002).

## 3. Contrato público de la API (Fase 5)
| Endpoint | Entrada | Salida | Fuente |
|---|---|---|---|
| `POST /api/query` | `QueryRequest` | `FinRAGResponse` | `contracts/api.py`, `contracts/generation.py` |
| `GET /api/health` | — | `HealthResponse` | `contracts/api.py` |
| `GET /api/eval/summary` | — | `list[AblationRow]` (D2 del plan de la Fase 5) | `contracts/eval.py` |

- Esquema congelado: `docs/api/openapi.json` (snapshot de `app.openapi()`; cambiarlo = cambiar la API → se escala).
- Tipos del frontend: generados con `openapi-typescript` en `frontend/src/api/schema.d.ts`; prohibido escribirlos a mano.
- Sin streaming en v1 (ADR-002): el verificador necesita el JSON completo.

## 4. Reglas de publicación
- `/api/eval/summary` lee `eval/config/ablation_manifest.yaml`; nunca escanea `eval/reports/`.
- Una fila con `run_id: null` o sin informe FINAL no se publica como número (se marca incompleta).
- Ningún número del frontend está hardcodeado: todo sale de la API.

## 5. Configuración servida (punteros, no valores)
- Reranker por defecto y backend: `backend/src/finrag/retrieval/config.py` + ADR-004.
- τ por reranker y backend: `eval/config/tau.json` (`default`).
- Embeddings, Qdrant y colección: `backend/src/finrag/retrieval/config.py`, `.env.example`.
- Proveedores LLM y orden de fallback: `backend/src/finrag/generation/config.py`, ADR-001.

## 6. SLO
- Demo (HF `cpu-basic`, 2 vCPU, medido en el propio Space): p50 ≤ 25 s · p95 ≤ 35 s de extremo a extremo (ADR-004, revisiones Fases 4 y 6).
- Despliegue: demo pública en vivo en un Space Docker de HF PRO (≤ 15 €/mes con tope duro) + sistema completo en
  local a 0 € con `docker compose` (ADR-006).
- La UI muestra el progreso por etapa mientras espera (ADR-002, consecuencias).

## 7. Observabilidad (Fase 5)
- Spans según las etapas ejecutadas: `stage.retrieval`, `stage.rerank` (solo `hybrid_rerank`),
  `stage.gate`, y `stage.llm` + `stage.verifier` (solo si el gate pasa); atributos `abstention_reason` y `error_kind`.
- `error_kind` distingue fallo del proveedor LLM de fallo interno del verificador.
- Verificados en `make check` con un exportador OpenTelemetry en memoria (AGENTS.md §6.5).

## 8. Calidad y pruebas
- `make check`: ruff, formato, pytest, contrato OpenAPI, consistencia de configuración y, con
  frontend, `tsc --noEmit` + `npm run build` (AGENTS.md §6.5).
- TDD estricto: API, contratos, observabilidad y lógica de estado y citas del frontend.
  Exentos: maquetación visual (humo + build) e infraestructura/CI/deploy de la Fase 6.

## 9. Punteros
- Contratos: `backend/src/finrag/contracts/`
- Decisiones: `docs/adr/`
- Plan de la fase en curso: `docs/phases/FASE_6_PLAN_TICKETS.md`
- Métricas: `eval/reports/ABLATION.md` (generado desde `eval/config/ablation_manifest.yaml`)
- Estado vivo y hallazgos abiertos: `MEMORY.md`
