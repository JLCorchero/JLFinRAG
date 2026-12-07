# Fase 5: API, observabilidad y UI React (entregable)

- **Rama:** `fase-5-api-ui` (24 commits sobre `main`)
- **Protocolo:** v2.1 (AGENTS.md §6). Implementador A: Haiku 5.5. Implementador B: GPT-6 Luna (OpenCode, `github-copilot/gpt-6-luna`). Todos en `medium`.
- **Estado:** pendiente de la auditoría de cierre de Neon.

## 1. Resultado
- **API FastAPI** (`backend/src/finrag/api/`):
  - `POST /api/query`, `GET /api/health` y `GET /api/eval/summary`;
  - factoría `create_app(deps, *, tracer_provider)` con inyección como patrón único;
  - snapshot OpenAPI en `docs/api/openapi.json`.
- **Observabilidad:**
  - spans `finrag.answer`, `stage.retrieval`, `stage.rerank`, `stage.gate`, `stage.llm` y `stage.verifier`, con `abstention_reason` y `error_kind`;
  - telemetría nativa de FastAPI;
  - Phoenix local opcional (`docker compose --profile obs`);
  - sin el texto de la consulta ni de los fragmentos en los spans.
- **Frontend** (`frontend/`):
  - Vite + React 19 + TypeScript strict + Tailwind 4 + shadcn/ui;
  - pantalla dividida con chat, filtros por norma, modo y prompts de ejemplo (incluidos la trampa y el prompt injection);
  - chips de cita `[NORMA · Art. X]`;
  - tarjeta "No lo sé" con su motivo;
  - Inspector de Evidencia: texto literal, enlace oficial y traza (barras del reranker frente a τ, tabla denso/disperso/RRF y latencias);
  - pestaña Métricas & Ablation.
- **Contract testing:**
  - `test_openapi_snapshot` (app ↔ snapshot);
  - `check:api` (snapshot ↔ `schema.d.ts`, en `make check`);
  - fixtures del frontend validadas con `FinRAGResponse.model_validate` y `list[AblationRow]`.
- **Control de regresiones sin LLM:** `test_config_consistency.py` (τ por defecto ↔ código, manifiesto ↔ informes FINAL).
- **`make check`:** ruff, 717 tests de pytest, `frontend-check` (deriva de tipos, `tsc`, 59 tests de Vitest y build).

### Métricas servidas (sin cambios respecto a la Fase 4; nivel B completo)
| Fila | Configuración | Recall@5 | Cit. P | Cit. R | Abst. F1 | Faith. | P50 / P95 (s) |
|---|---|---|---|---|---|---|---|
| B1 | Dense | 0,838 | 0,872 | 0,775 | 0,821 | 0,945 | 3,7 / 7,4 |
| B2 | Híbrido RRF | 0,875 | 0,887 | 0,800 | 0,889 | 0,921 | 0,5 / 2,8 |
| B3 | + MiniLM fp32 | 0,875 | 0,827 | 0,663 | 0,762 | 0,955 | 1,9 / 3,2 |
| **B4** | **+ bge onnx-int8 (servida)** | **0,925** | **0,847** | **0,825** | **0,865** | **0,907** | **16,6 / 26,7** |
| B5 | + bge fp32 | 0,913 | 0,840 | 0,825 | 0,889 | 0,897 | 29,7 / 45,3 |

Fuente: `eval/reports/ABLATION.md`. Las latencias de B1–B3 están dominadas por la caché del LLM.

## 2. Tickets y evidencia del TDD
| Ticket | Contenido | Implementador | Commits (rojo → verde) |
|---|---|---|---|
| T5.0 | Consistencia de configuración sin LLM | Haiku | d8b38b1 → 97af96f |
| T5.1a | Contrato `AblationRow` / `EvalReportSummary` | Opus (crítico) | 028a51d → 3a44b77 |
| T5.1 | App, `/api/health`, `/api/eval/summary` y snapshot | Luna | e7c1aa5 → dc8926f |
| T5.2 | `POST /api/query` (lock, 503) | Luna | 703e773 → cc3a29a |
| T5.3 | Spans por etapa, Phoenix | Luna | c8018a7 → 67bf247 |
| T5.4 | Scaffold frontend, `make openapi`, deriva | Haiku (Orca) | a8b3ff2 (exento: smoke) |
| T5.5 | Cliente, máquina de estados, citas y hook | Luna | 4130fa8 → 5780112 |
| T5.6 | UI split-screen e Inspector | Luna | d2f3eb1 (maquetación exenta; tests de interacción CA1–CA8) |
| T5.7 | Pestaña Métricas & Ablation | Haiku | 07ae042 (maquetación exenta; tests CA1–CA7) |

**Cambios autorizados en tests ya aprobados.** Todos tienen su propio commit y ninguno relaja aserciones:
- **6e48604 (T5.1a):** el glob de informes reales pasa a `test_*.json`; antes incluía los `tau_proposal_*`.
- **7e57bba (T5.0):** reordena el setup de CA1, que sobrescribía `tau.json`. Lo detectó Haiku vía `ask`.
- **36e9c47 (T5.3):** dos ajustes detectados por Luna vía `ask`.
  - CA2: el reranker falso daba un score secundario por encima de τ.
  - CA10: se pide "descendiente" del span HTTP, no hijo directo, porque FastAPI interpone `fastapi.endpoint`.
- **0b17ced (T5.3):** la factoría falsa de T5.2 acepta el kwarg `tracer_provider`. Sustituye a un parche de inspección de firmas que se eliminó del código.
- **Tests añadidos por Opus en commits `feat`:** solo añaden, no relajan.
  - 5780112: regresión de dos `submit` en el mismo tick.

## 3. Decisiones y ADR
- **ADR-005:**
  - D1: dependencias (`fastapi`, `uvicorn` base, `opentelemetry-sdk`, `arize-phoenix-otel` y el stack frontend);
  - D2: `/api/eval/summary` → `list[AblationRow]` sin `per_case`;
  - D3: Phoenix local con `tracer_provider` inyectable, nunca global;
  - D4: el ajuste de latencia pasa a la Fase 6.
- **AGENTS.md §6.5** (propuestas de Neon aplicadas): contract testing OpenAPI, ODD con exportador en memoria, control de regresiones sin LLM, Fase 6 exenta del TDD estricto, `SPEC.md` como índice de punteros y política de skills (incluidas las de FastAPI).
- **`SPEC.md`:** índice vivo de 62 líneas.
- **Skills del proyecto versionadas** (6ac6ac9). `python-executor` está instalada, pero excluida por política.

## 4. Correcciones de Opus en la revisión
- **T5.3:** quitada la inspección de firmas (`inspect.signature`) en `create_app` y las asignaciones redundantes de `error_kind` en `engine.py`.
- **T5.5:** dos `submit` en el mismo tick calculaban el mismo `requestSeq` y la consulta quedaba en `loading`. Se añadió un espejo síncrono en un ref y un test de regresión.
- **T5.6:** etiquetas de normas con los `short_label` del catálogo (`Record<Norma, string>`) y "—" para rangos nulos.

## 5. Smoke real
Todo en el contenedor `ml` del Mac Intel, CPU:
- **T5.2:**
  - caso dorado → respuesta con cita;
  - trampa → `low_retrieval_score`;
  - consulta vacía → 422.
- **T5.3 (con Phoenix):**
  - la paella se abstiene por τ;
  - Phoenix recibe `POST /api/query > fastapi.endpoint > finrag.answer > stage.*` con `gate.passed=False`.
- **T5.6 (navegador, Vite + API):**
  - DORA · TLPT se contesta con 2 citas (Art. 26.1-3 y 26.8-9) en 89 s;
  - la trampa SEPBLAC se abstiene con "máximo 0.072 < τ 0.121" en 24 s.

## 6. Limitaciones conocidas y pendientes
- **Latencia en el Mac Intel:** 24–120 s por consulta, por encima del SLO de la demo (p50 ≤ 25 s). Domina el reranker bge int8 en CPU. Se mide y ajusta en HF Spaces (D4, Fase 6).
- **gpt-oss-20b se abstiene (`llm_declined`) en preguntas libres:** por ejemplo, la definición de criptoactivo en MiCA, aunque la recuperación sea buena. Por eso los prompts de ejemplo salen del dataset dorado. Pendiente: comparar con Gemini, el primario configurado.
- **Fase 6:**
  - `normas.ts` importa `docs/api/openapi.json` en build, así que el contexto Docker del frontend debe incluir `docs/api`;
  - servir el build con `app.frontend()`;
  - CI;
  - deploy a 0 €.
- **Fuera de alcance:** streaming (ADR-002), `finrag-mcp` (requiere un ADR propio) y el modo oscuro.

## 7. Comandos
```bash
make install                 # uv sync + npm ci
make check                   # ruff + pytest + frontend-check
make openapi                 # regenera snapshot y schema.d.ts (cambio de API pública: se escala)
docker compose --profile obs up -d qdrant phoenix
PHOENIX_COLLECTOR_ENDPOINT=http://phoenix:6006/v1/traces \
  docker compose --profile obs run --rm -p 8000:8000 ml \
  uv run uvicorn --factory finrag.api.app:create_app --host 0.0.0.0 --port 8000
npm --prefix frontend run dev   # http://localhost:5173 (proxy /api → :8000)
```
