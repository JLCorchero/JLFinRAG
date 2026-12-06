# Fase 5 — Plan de tickets (API, observabilidad y UI)

- **Rama:** `fase-5-api-ui` · **Protocolo:** SDD + TDD v2.1 (AGENTS.md §6) · **Spec:** `SPEC.md`
- **Estado:** pre-revisado por Neon (APROBADO CON CONDICIONES, 0 P0; P1-1 a P1-4 y P2 aplicados) · **D1–D4 aprobadas por el usuario (2026-12-06), ADR-005.**
- **Implementadores:** A = Haiku 5.5 (subagente) · B = GPT-6 Luna (OpenCode, worker de Orca).
- Cada ticket: Entrega 1 (tests en rojo) → commit `test(T5.x)` → Entrega 2 → smoke de Opus → `feat(T5.x)`.

## Decisiones previas (requieren al usuario; ruta protegida o dependencia)
- **D1 · Dependencias (ADR-005):**
  - backend: `fastapi`, `uvicorn` base (sin `[standard]`: evita extras nativos en el Mac Intel), `opentelemetry-sdk` y `arize-phoenix-otel`;
  - frontend: Vite, React, TS, Tailwind, shadcn/ui, `openapi-typescript`, Vitest y Testing Library.
  - Opus las añade en `pyproject.toml`/`package.json` antes del ticket que las usa.
- **D2 · Contrato de `/api/eval/summary`:**
  - nuevo modelo `AblationRow {nivel, fila, etiqueta, nota, status: "final"|"incompleta", report: EvalReportSummary | None}`
    → respuesta `list[AblationRow]` en el orden del manifiesto; validador: `status == "final"` ⇔ `report is not None`;
  - `EvalReportSummary` = `EvalReport` sin `per_case` (y `EvalReport` hereda de él: sin duplicar campos) para no servir ~200 KB;
  - incluye `EvalReport.reranker_backend` (P2-3 de la Fase 4), opcional para no romper los informes existentes.
  - Sustituye a `list[EvalReport]` del ADR-002 (se anota allí).
- **D3 · Observabilidad:** Phoenix local (OSS, OTel nativo, 0 €) frente a Langfuse Free. Recomendación:
  - Phoenix en desarrollo;
  - en HF Spaces, exportador desactivado (spans solo en memoria y logs).
- **D4 · Latencia:** el ajuste de top-k / `max_length` exige recalibrar τ en `calibration` y repetir `test`.
  Propuesta: fuera de la Fase 5; se mide en HF Spaces en la Fase 6 y se decide con números.

## Tickets
| # | Título | Impl. | Tamaño | Depende de | Skills |
|---|---|---|---|---|---|
| T5.0 | Control de regresiones sin LLM (`test_config_consistency.py`) | A | ~80 | — | python-testing-patterns |
| T5.1 | App FastAPI: factoría, `GET /api/health`, `GET /api/eval/summary`, snapshot OpenAPI | B | ~300 | D1, D2 | pydantic, python-testing-patterns |
| T5.2 | `POST /api/query` sobre `FinRAGEngine` (ciclo de vida, errores, límites) | B | ~250 | T5.1 | pydantic, python-testing-patterns |
| T5.3 | Observabilidad: spans por etapa + `error_kind`, exportador en memoria, Phoenix en compose | B | ~250 | T5.2, D3 | python-testing-patterns |
| T5.4 | Scaffold del frontend + `make openapi` + comprobación de deriva de tipos | A (Orca) | ~200 | T5.2 | frontend-design, seo |
| T5.5 | Lógica del frontend: cliente API, máquina de estados, citas (Vitest) + fixtures validados contra Pydantic | B | ~300 | T5.4 | python-testing-patterns |
| T5.6 | UI split-screen: chat, estado de abstención, Inspector de Evidencia con traza vs τ | B | ~400 | T5.5 | frontend-design, accessibility |
| T5.7 | Pestaña Métricas & Ablation desde `/api/eval/summary` | A | ~200 | T5.5 | frontend-design, accessibility |

## Criterios de aceptación (resumen; la spec completa de cada ticket va en su dispatch)
- **T5.0:**
  - `tau.json["default"]` = clave del reranker/backend por defecto de `retrieval/config.py`;
  - cada `run_id` no nulo del manifiesto existe como informe FINAL en `eval/reports/`;
  - filas, niveles y etiquetas únicas;
  - sin red ni modelos; < 1 s.
  - El marcado de filas incompletas de `/api/eval/summary` (AGENTS.md §6.5) se cubre en T5.1, donde nace el endpoint.
- **T5.1:**
  - factoría `create_app(deps)` con dependencias inyectables: **patrón único** de la fase (sin `app.dependency_overrides`);
    con `deps` inyectado, el `lifespan` no carga pesos ni conecta a Qdrant (verificado con `with TestClient(app)`);
  - `/api/health` cumple `HealthResponse` (`degraded` si Qdrant cae, sin 500);
  - `/api/eval/summary` lee el manifiesto: `status="incompleta"` y `report=None` si `run_id` es nulo o el informe falta o no es FINAL;
  - `test_openapi_snapshot` compara `app.openapi()` con `docs/api/openapi.json`.
- **T5.2:**
  - 422 en petición inválida (vacía, > 2000 caracteres, campos extra);
  - fallo de todos los proveedores → `FinRAGResponse` abstenida con su motivo (nunca 500 con traza);
  - fallo de infraestructura en la recuperación (p. ej. Qdrant caído) → HTTP 503 con mensaje limpio, sin traza ni datos del usuario;
  - modelos cargados una vez en el `lifespan`;
  - `mode` y `filters` llegan al motor;
  - smoke real: petición contra la app con Qdrant local.
- **T5.3:**
  - instrumenta `retrieval/pipeline.py` y `generation/engine.py` (no solo `api/`);
  - spans según las etapas ejecutadas (`SPEC.md` §7): `stage.rerank` solo en `hybrid_rerank`; `stage.llm` y `stage.verifier` solo si el gate pasa;
  - el `except` del verificador en `engine.py` marca `error_kind="verifier_error"` antes de degradar a abstención;
  - `tracer_provider` inyectable en `create_app`/`FinRAGEngine` (en tests, `InMemorySpanExporter` + `SimpleSpanProcessor`; nunca el provider global); en desarrollo, Phoenix con `register(..., batch=True, set_global_tracer_provider=False)` y `shutdown()` en el `lifespan`;
  - `error_kind` ∈ {`provider_error`, `verifier_error`, `none`};
  - el gate τ y el verificador registran su resultado;
  - sin servicio externo en tests.
- **T5.4:**
  - Vite + React + TS strict + Tailwind + shadcn/ui;
  - `make openapi` regenera el snapshot y `schema.d.ts`;
  - `make check` falla si hay deriva;
  - `tsc --noEmit` y `npm run build` en verde;
  - `<html lang="es">` y metadatos básicos en `index.html`;
  - exento de TDD (smoke).
- **T5.5:**
  - estados `idle`/`loading(etapa)` (progreso estimado en cliente por temporizador, sin SSE)/`answered`/`abstained`/`error`;
  - cada chip de cita resuelve a un `Citation` existente (nunca un id inventado);
  - fixtures JSON validados en pytest con `FinRAGResponse.model_validate`.
- **T5.6:**
  - citas `[NORMA · Art. X]` clicables que abren el Inspector;
  - abstención visualmente distinta con su `AbstentionReason`;
  - traza (denso, disperso, RRF, reranker) con la línea de τ;
  - prompts de ejemplo, incluidos el caso trampa y el de prompt injection;
  - WCAG 2.2 AA en navegación por teclado y contraste;
  - humo + build.
- **T5.7:**
  - tabla de filas A/B del manifiesto;
  - las filas incompletas se muestran como "pendiente", sin números;
  - ningún número hardcodeado.

## Fuera de alcance de la Fase 5
- Despliegue, CI y Dockerfile no-root (Fase 6).
- Streaming (ADR-002).
- `finrag-mcp` (candidato con ADR propio).
- Ajuste de latencia (D4).

## Resolución de la pre-revisión de Neon
- P1-1 a P1-4: aplicados. P2-1 a P2-3: aplicados (el ajuste de punteros de `SPEC.md` se completa al aprobarse D2).
- Preguntas de desafío:
  1. Payload: `EvalReportSummary` sin `per_case` (ver D2).
  2. Inyección: solo `create_app(deps)`.
  3. B2 ya es FINAL (manifiesto sin `run_id: null`); el gate de "cero filas pendientes" queda obligatorio al publicar en la Fase 6.
