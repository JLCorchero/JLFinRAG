# ADR-005 — Dependencias de la Fase 5: API, observabilidad y frontend

- **Estado:** Aceptado (2026-12-06, decisión del usuario tras la pre-revisión de Neon: APROBADO CON CONDICIONES, 0 P0)
- **Implementación:** Fase 5 (`docs/phases/FASE_5_PLAN_TICKETS.md`, decisiones D1–D4)

## Contexto
La Fase 5 construye la API pública, la observabilidad y la UI (ADR-002). AGENTS.md §1 exige coste 0 €
y prohíbe añadir dependencias sin ADR. Además, AGENTS.md §6.5 (2026-12-06) incorpora contract testing
en el borde OpenAPI y spans verificados en tests con un exportador en memoria.

## Decisión

### D1 · Dependencias (todas open source y gratuitas)
- **Backend:** `fastapi`, `uvicorn` **base** (sin `[standard]`, para evitar extras nativos en el Mac Intel),
  `opentelemetry-sdk` y `arize-phoenix-otel`. Las añade Opus 5.5 en `pyproject.toml`/`uv.lock` antes del
  ticket que las usa.
- **Frontend:** Vite, React, TypeScript (strict), Tailwind CSS, shadcn/ui, `openapi-typescript`, Vitest y
  Testing Library, en `frontend/package.json`.

### D2 · Contrato de `GET /api/eval/summary`
- Respuesta `list[AblationRow]` en el orden de `eval/config/ablation_manifest.yaml`:
  `AblationRow {nivel, fila, etiqueta, nota, status: "final" | "incompleta", report: EvalReportSummary | None}`,
  con validador `status == "final"` ⇔ `report is not None`.
- `EvalReportSummary` = `EvalReport` sin `per_case`; `EvalReport` hereda de él (sin duplicar campos).
  Evita servir unos 200 KB por petición.
- `EvalReport` gana `reranker_backend` **opcional** (P2-3 de la Fase 4), para no invalidar los informes existentes.
- Sustituye a `list[EvalReport]` del ADR-002 (anotado allí).

### D3 · Observabilidad: Arize Phoenix local
- OpenTelemetry nativo, OSS, sin cuenta ni cuotas. En desarrollo, Phoenix en `docker-compose`.
- `tracer_provider` **inyectable** (`create_app`, `FinRAGEngine`); nunca el provider global, que solo se
  fija una vez por proceso y contaminaría los tests. En tests: `InMemorySpanExporter` + `SimpleSpanProcessor`.
  En desarrollo: `register(..., batch=True, set_global_tracer_provider=False)` y `shutdown()` en el `lifespan`.
- En HF Spaces (Fase 6), el exportador queda desactivado: spans en memoria y logs, sin servicio externo.

### D4 · Latencia
- El ajuste de top-k y `max_length` (que obliga a recalibrar τ en `calibration` y repetir `test`) queda
  para la Fase 6, medido en HF Spaces. La Fase 5 solo añade el progreso por etapas en la UI.

## Alternativas descartadas
- **Langfuse Free:** SaaS con cuenta y cuotas; dependencia externa innecesaria en un producto a 0 €.
- **`list[EvalReport]` completo:** payload grande y sin estado de fila (no permite marcar filas incompletas).
- **`app.dependency_overrides`:** se fija un único patrón de inyección (`create_app(deps)`) para toda la fase.
- **`uvicorn[standard]`:** extras nativos (uvloop, httptools) sin beneficio medible para la demo.

## Consecuencias
- (+) Contrato tipado de punta a punta y observabilidad verificable sin servicios externos en CI.
- (+) `/api/eval/summary` cumple la regla de publicación (filas incompletas marcadas, nunca números inventados).
- (−) Instrumentar el core (`retrieval/pipeline.py`, `generation/engine.py`) toca código ya auditado: se cubre
  con TDD estricto en T5.3.
- (−) La latencia de la demo puede rozar el SLO hasta el ajuste de la Fase 6.
