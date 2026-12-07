# Auditoría de Cierre — Fase 5: API, Observabilidad y UI React (`review_round 1`)

- **Auditor:** Gemini 4 Neon (`medium`, Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-07
- **Alcance:** `git diff main...fase-5-api-ui` (rama `fase-5-api-ui`, 25 commits sobre `main`), `SPEC.md`, `docs/phases/FASE_5_PLAN_TICKETS.md`, `docs/adr/ADR-005-api-observabilidad-y-frontend-fase-5.md`, `docs/phases/FASE_5_ENTREGABLE.md`, `backend/src/finrag/api/`, `backend/src/finrag/contracts/eval.py`, `backend/src/finrag/retrieval/pipeline.py`, `backend/src/finrag/generation/engine.py`, `backend/tests/api/`, `backend/tests/observability/`, `backend/tests/eval/test_config_consistency.py`, `frontend/src/`, `frontend/scripts/check-api-drift.mjs`, `docker-compose.yml`, `pyproject.toml`, `frontend/package.json` y ejecución directa de `make check`.

---

## Veredicto: **`APROBADO CON CONDICIONES`**

Fase 5 muy bien ejecutada bajo el protocolo v2.1: **`make check` en verde completo** (`ruff check` + `ruff format --check`, **717 passed, 13 deselected** en `pytest`, `check:api` sin deriva, `tsc --noEmit`, **59 passed** en Vitest y `vite build` limpio), disciplina TDD verificada ticket a ticket sin ningún test relajado, contract testing OpenAPI ↔ TypeScript ↔ fixtures Pydantic funcionando de extremo a extremo, spans OpenTelemetry privados sin fugas de consulta ni de fragmentos, manejo de `503` sin stacktrace y coste 0 € estricto.

Quedan **0 `P0`**, **2 `P1`** (seguridad defensiva de enlaces externos y landmark `<main>` / skip-link roto en la pestaña de métricas) y **3 `P2`** — todos `aplicable-directo` sin tocar rutas protegidas.

---

## Verificación TDD ticket a ticket (`AGENTS.md §2.D`, `§6.4 Etapa 3`)

| Ticket | Commits (`test` → `feat`) | Salida roja previa | Diff de tests `test..feat` | Valoración |
| :--- | :--- | :---: | :--- | :--- |
| **T5.0** | `d8b38b1` → `7e57bba` → `97af96f` | Sí | Reordenación del setup de CA1 (`7e57bba`, vía `ask`, autorizado por Opus) | Cumple ✅ |
| **T5.1a** | `028a51d` → `6e48604` → `3a44b77` | Sí | Glob `*.json` → `test_*.json` (`6e48604`, autorizado por Opus) | Cumple ✅ |
| **T5.1** | `e7c1aa5` → `dc8926f` | Sí | **0 cambios** | Cumple ✅ |
| **T5.2** | `703e773` → `cc3a29a` | Sí | **0 cambios** | Cumple ✅ |
| **T5.3** | `c8018a7` → `36e9c47` → `0b17ced` → `67bf247` | Sí | Ajustes CA2/CA10 (`36e9c47`, vía `ask`) y firma `tracer_provider` en fake de T5.2 (`0b17ced`), ambos en commits propios autorizados | Cumple ✅ |
| **T5.4** | `a8b3ff2` | Exento (`§6.5`) | Scaffold + `check:api` + `tsc` + `build` | Cumple ✅ |
| **T5.5** | `4130fa8` → `5780112` | Sí | +1 test de regresión añadido por Opus (doble `submit` en el mismo tick); 0 aserciones relajadas | Cumple ✅ |
| **T5.6** | `d2f3eb1` | Exento (`§6.5`) | Maquetación visual exenta; incluye 11 tests de interacción (`App.ui.test.tsx`, CA1–CA8) | Cumple ✅ |
| **T5.7** | `07ae042` | Exento (`§6.5`) | Maquetación visual exenta; incluye 9 tests de interacción (`MetricsView.test.tsx`, CA1–CA7) | Cumple ✅ |

---

## Auditoría cruzada (`SPEC.md` ↔ tests ↔ código ↔ docs)

- **`SPEC.md` (62 líneas):** índice puro de punteros sin valores mutables; alineado con `ADR-005` y `docs/api/openapi.json`.
- **API y `503`:** `create_app(deps, *, tracer_provider)` como patrón único (sin `dependency_overrides`), `query_lock` serializando los modelos locales, `422` por Pydantic, `FinRAGResponse` abstenida ante fallo de proveedores LLM y `HTTP 503` con mensaje fijo sin stacktrace ante fallo de `retriever.retrieve`.
- **Contratos (`contracts/eval.py`):** `EvalReportSummary` sin `per_case`, `EvalReport(EvalReportSummary)` con `reranker_backend` opcional y `AblationRow` con validador `status == "final"` ⇔ `report is not None`.
- **Observabilidad y privacidad de spans:**
  - `retrieval/pipeline.py` y `generation/engine.py` usan `record_exception=False, set_status_on_exception=False` y solo registran metadatos técnicos (`finrag.request_id`, `finrag.mode`, `finrag.status`, `abstention_reason`, `error_kind`, `exception.type`, `gate.*`, `llm.*`, `verifier.passed`, `retrieval.*`, `rerank.*`). Ningún span ni evento contiene texto de la consulta, de los fragmentos ni de la respuesta (verificado además por `_assert_private` en `backend/tests/observability/test_spans.py`).
  - `error_kind` distingue `provider_error`, `verifier_error` y `none`; en `engine.py:287-290` se marca `verifier_error` antes de degradar.
  - `api/telemetry.py` usa `register(..., batch=True, set_global_tracer_provider=False, auto_instrument=False)` cuando hay `PHOENIX_COLLECTOR_ENDPOINT` y `SDKTracerProvider()` local sin exportador en caso contrario; `app.py:55-56` ejecuta `shutdown()` en el `finally` del `lifespan`.
- **Contract testing OpenAPI:** `test_openapi_snapshot` compara `app.openapi()` con `docs/api/openapi.json`, `frontend/scripts/check-api-drift.mjs` regenera y compara `schema.d.ts` en `make check`, y `backend/tests/api/test_frontend_fixtures.py` valida las 6 fixtures JSON contra `FinRAGResponse` y `list[AblationRow]`.
- **Seguridad UI, accesibilidad y coste 0 €:**
  - Cero usos de `dangerouslySetInnerHTML` / `innerHTML` en `frontend/src/`.
  - Contrastes WCAG 2.2 AA verificados (`#183238`, `#526561`, `#287267` y `#8a2f2f` sobre `#ffffff`/`#f3f6f4` superan 4.5:1), navegación por teclado en `tablist` (`ArrowLeft`/`ArrowRight`/`Home`/`End`), `<html lang="es">` y metadatos en `frontend/index.html`.
  - **Coste 0 €:** `fastapi`, `uvicorn` base (sin `[standard]`), `opentelemetry-sdk`, `arize-phoenix-otel`, Phoenix en `docker-compose.yml` bajo `profiles: ["obs"]`, y stack React/Vite/Tailwind/Vitest 100 % OSS.
  - **Secretos:** escaneo completo de `git diff main...fase-5-api-ui` con **0 secretos**.

---

## `P0` (Bloqueantes)

- **Ninguno.**

---

## `P1` (Alto impacto 2027)

### `P1-1` [`aplicable-directo`] — Enlace externo en el Inspector sin validación defensiva de esquema (`http:`/`https:`)
- **Ubicación:** `frontend/src/components/EvidenceInspector.tsx:35-45`
- **Problema:** `href={citation.url_oficial}` se renderiza directamente. Aunque el backend valida `HttpUrl` en Pydantic, la UI no aplica defensa en profundidad frente a esquemas peligrosos (`javascript:`, `data:`, `vbscript:`) en caso de proxy alterado, caché corrupta o fixture malformado.
- **Cambio exacto:** añadir un helper `safeExternalUrl(raw: string): string | null` en `EvidenceInspector.tsx` que parsee con `new URL(raw)` y solo acepte `protocol === "https:" || protocol === "http:"`; si devuelve `null`, no renderizar el `<a>` (o mostrar texto plano). Añadir un test negativo en `frontend/src/App.ui.test.tsx` verificando que una URL `javascript:` no se renderiza como enlace clicable.

### `P1-2` [`aplicable-directo`] — Landmark `<main>` oculto y skip-link roto al activar la pestaña "Métricas & Ablation"
- **Ubicación:** `frontend/src/App.tsx:73`, `frontend/src/App.tsx:129-206`
- **Problema:** el enlace `"Saltar al contenido"` (`href="#contenido-principal"`) apunta al `<main id="contenido-principal">` que está **dentro** de `<div id="panel-consulta" hidden={tab !== "consulta"}>`. Al cambiar a la pestaña `"Métricas & Ablation"`, `#panel-consulta` pasa a `hidden`: la página queda sin landmark `<main>` visible y el skip-link apunta a un nodo oculto, incumpliendo WCAG 2.2 AA (2.4.1 *Bypass Blocks* y estructura de landmarks).
- **Cambio exacto:** mover `<main id="contenido-principal">` fuera de ambos `tabpanel` (envolviendo `#panel-consulta` y `#panel-metricas`), y dejar dentro de `#panel-consulta` un `<div>` con las clases del grid (`mx-auto grid max-w-[90rem] ...`). Añadir una aserción en `frontend/src/App.ui.test.tsx` (o `MetricsView.test.tsx`) comprobando que `<main>` sigue visible tras cambiar a la pestaña de métricas.

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`backend/src/finrag/api/app.py:102-108`): `getattr(request.state, "request_id", None)` siempre devuelve `None` porque ningún middleware asigna `request_id` en `request.state`, y se llama a `logger.exception(..., exc_info=False)`. Cambiar a `logger.error("Fallo del motor de consulta (%s).", type(exc).__name__)` (o generar un `request_id` local / leerlo del span actual si se quiere correlacionar) para evitar campos `request_id=None` en logs de `503`.
- **`P2-2` [`aplicable-directo`]** (`frontend/src/components/EvidenceInspector.tsx:31-48`): `ADR-002` incluye la jerarquía (`titulo`/`capitulo`/`seccion`) en el Inspector de Evidencia. El `LegalChunk` completo ya viaja en `response.retrieval_trace.final` (emparejable por `item.chunk.chunk_id === citation.chunk_id`); renderizar una línea de miga de pan con `[titulo, capitulo, seccion].filter(Boolean).join(" › ")` cuando exista mejora la trazabilidad sin tocar contratos.
- **`P2-3` [`aplicable-directo`]** (`backend/tests/api/test_openapi.py:16-17`): añadir `assert "/api/query" in schema["paths"]` junto a `/api/health` y `/api/eval/summary` para simetría explícita con los tres endpoints de `SPEC.md §3`.

---

## Preguntas de desafío para Opus 5.5

1. **`normas.ts` acoplado a `docs/api/openapi.json` en tiempo de build:** como anotas en `FASE_5_ENTREGABLE.md §6`, `frontend/src/lib/normas.ts:1` importa `../../../docs/api/openapi.json?raw`, lo que obliga a que el contexto Docker de la Fase 6 incluya `docs/api/` y además empaqueta ~1.485 líneas de JSON entero en el bundle JS de producción (`dist/assets/*.js`, ~323 KB) solo para leer un array de 10 strings (`Norma.enum`). ¿No conviene en Fase 6 (o en `make openapi`) extraer solo `NORMA_OPTIONS` o leerlo de un módulo diminuto generado, evitando meter todo `openapi.json` en el bundle del navegador?
2. **Criterio de `llm_declined` con `gpt-oss-20b` en preguntas libres (`FASE_5_ENTREGABLE.md §6`):** si el modelo primario por defecto en la demo se abstiene con `llm_declined` en preguntas abiertas legítimas (como la definición de criptoactivo en MiCA) cuando la recuperación sí fue buena, un evaluador externo del portfolio probará preguntas fuera de los 6 ejemplos. ¿Vas a probar Gemini Flash como primario antes de congelar la configuración de HF Spaces en la Fase 6, y documentar si cambia `Citation Recall` / `Abstention F1`?
3. **Política de `MEMORY.md` y merge:** una vez aplicados los dos `P1` (`safeExternalUrl` y `<main>` común), ¿se mantiene `B2` ya completo en `ablation_manifest.yaml` (0 filas pendientes) para que `GET /api/eval/summary` arranque la Fase 6 listo para publicación sin necesidad de un commit de datos adicional?
