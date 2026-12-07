# Fase 6 — Entregable: CI/CD, demo pública y README

Rama `fase-6-ci-deploy` (21 commits sobre `main`; 52 ficheros, +8.197/−45). Plan: [`FASE_6_PLAN_TICKETS.md`](FASE_6_PLAN_TICKETS.md)
v3; pre-revisión de Neon en [`audits/FASE_6_prerevision_plan.md`](audits/FASE_6_prerevision_plan.md).

## Decisiones (ADR-006 v3 y revisión de ADR-004)
- **Demo en vivo** en un Space Docker de HF PRO (`cpu-basic`), con tope ≤ 15 €/mes con IVA (decisión del usuario).
  Gasto real: 9 $/mes de HF PRO; Qdrant Cloud Free y Groq gratuito. Local sigue a 0 €.
- **D1 (LLM):** se mantiene Groq `openai/gpt-oss-20b`. Gemini no se pudo medir: su capa gratuita devolvió 429 en todas
  las llamadas con el generador fijado a Gemini sin fallback. Decisión del usuario; documentado en ADR-006.
- **D3 (latencia):** medida en el Space, p50 21,9 s y p95 24,9 s (SLO p50 ≤ 25 s, p95 ≤ 35 s): no se prueban variantes.
- **D9 (despliegue):** el repo de un Space admite 1 GB y el ONNX INT8 pesa 1,3 GB, así que se publica en el repo de
  modelo público `JLCorchero/bge-reranker-v2-m3-onnx-int8` (decisión del usuario) y el build lo descarga con revisión
  fijada, verificando el sha256 con el que se calibró τ.
- **Repo:** licencia MIT. Se hace público tras la auditoría de seguridad que lanzará el usuario.

## Tickets
| Ticket | Resultado | Commits |
|---|---|---|
| T6.0 / T6.0b | Plan v3, ADR-006, enmiendas de AGENTS.md §1/§6.5, SPEC y MEMORY | `f1f2ea1`, `54971f5` |
| T6.1 (TDD) | Grabador de la demo (`python -m finrag.demo`), respaldo estático | `68df37a` → `5371f4e` |
| T6.2 (TDD) | Límite 4/min por IP y 150/día, comprobado antes del lock; 429 + `Retry-After`; estado `rate_limited` en la UI | `5f3c993` → `934c3ef` |
| T6.3 (TDD) | `app.frontend()` con fallback SPA solo para HTML, `/api/*` 404 JSON; imagen única no-root con modelos horneados | `f8b2f3e` → `a6000e3` |
| T6.4 | CI: `make check` y build de la imagen en push/PR; ping semanal de Qdrant | `5140d99` |
| T6.5 | Script `scripts/deploy_space.sh`, Qdrant Cloud con 1.523 puntos, Space privado `JLCorchero/finrag` | `7503b31`, `c3f8db2`, `6270ea3` |
| T6.6 | D3 medida en el Space (`scripts/measure_space_latency.py`); D1 cerrado con Groq | `de63d05`, `bdf39c0` |
| T6.6a (TDD) | `eval.run --generator groq|gemini`: la primera ejecución de D1 medía Groq desde la caché porque el runner fijaba Groq | `39c7adc`, `48152b0` (ajuste de 2 tests: faltaban `--split`/`--mode`), `914c2c1` |
| T6.7 | gitleaks sobre todo el historial: 0 hallazgos reales (4 falsos positivos en `.gitleaksignore`) | `00acac4` |
| T6.8 | README de nivel Senior, `docs/DESPLIEGUE.md`, licencia MIT | `2d70fff`, `865f15d` |

## Verificación
- `make check` tras el último commit: ruff OK, **790 passed** (backend), deriva de tipos OpenAPI OK, `tsc` OK,
  **70 passed** (Vitest), `npm run build` OK. CI de la rama en verde.
- Smokes ejecutados por Opus:
  - Imagen local con `BAKE_MODELS=1` y `HF_HUB_OFFLINE=1`: health, 1.523 puntos, UI 200, trampa abstenida
    (`low_retrieval_score`).
  - Space: build en 150 s; health `ok`; `/api/eval/summary` con 11 filas y 0 incompletas; trampa abstenida
    y DORA con cita `[DORA · Art. 19.4-5]`.
  - Límite en el Space: 4 consultas pasan y la 5.ª, con un `X-Forwarded-For` falso, recibe 429 con `Retry-After`.
  - Latencia: 56/56 consultas, informe `eval/reports/latency_space_bge-int8_k10_20261207.json`. Hubo un
    `provider_error` puntual (MN-011) que no se reproduce al repetir. ADV-003 y ADV-004 salieron de la caché del LLM de
    la API (se habían lanzado en la prueba previa); no cambia p50 ni p95.

## Pendiente y limitaciones
- El ping manual de `qdrant-keepalive.yml` solo puede lanzarse tras el merge a `main` (`workflow_dispatch` exige la rama
  por defecto); los secretos ya están en GitHub.
- La rama `fase-6-ci-deploy` es la que tiene el CI; `main` lo recibe con el merge.
- `/api/health` informa `llm_primary` (Gemini, el valor de configuración) aunque la cadena servida empiece por Groq;
  `llm_active_provider` sí muestra `groq`.
- `QDRANT_URL` en el `.env` local apunta el contenedor `ml` a Qdrant Cloud (documentado en `docs/DESPLIEGUE.md`).
- Repo y Space siguen privados hasta la auditoría de seguridad del usuario.
