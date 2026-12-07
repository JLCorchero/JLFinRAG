# Auditoría de Cierre — Fase 6: CI/CD, Demo Pública y README (`review_round 1`)

- **Auditor:** Gemini 4 Neon (`medium`, Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-08
- **Alcance:** `git diff main..fase-6-ci-deploy` (22 commits, 53 ficheros, +8.247/−45), `AGENTS.md` (§2.D, §3.1, §6), `SPEC.md`, `docs/phases/FASE_6_PLAN_TICKETS.md` (v3), `docs/adr/ADR-006-despliegue-demo-y-ci.md`, `docs/adr/ADR-004-reranker-backend-y-latencia.md` (rev. Fase 6), `docs/phases/FASE_6_ENTREGABLE.md`, `backend/src/finrag/api/rate_limit.py`, `app.py`, `factory.py`, `contracts/api.py`, `docker/app.Dockerfile`, `scripts/deploy_space.sh`, `scripts/measure_space_latency.py`, `.github/workflows/check.yml`, `qdrant-keepalive.yml`, `eval/run.py`, `README.md`, `docs/DESPLIEGUE.md`, `.gitleaksignore` y ejecución directa de `make check`.
- **APIs verificadas con Context7:** FastAPI `0.165.2` (`app.frontend`), Hugging Face Hub (`huggingface_hub.hf_hub_download` / `snapshot_download` con `revision`, `local_dir`, `allow_patterns`, `HF_HUB_OFFLINE`), HF Spaces Docker y Qdrant Cloud Free.

---

## Veredicto: **`APROBADO CON CONDICIONES`**

Excelente cierre de la Fase 6 y del proyecto: **`make check` en verde completo** (`ruff check` + `ruff format --check`, **790 passed, 13 deselected** en pytest, `check:api` sin deriva OpenAPI ↔ `schema.d.ts`, `tsc --noEmit`, **70 passed** en Vitest y `vite build` limpio en 285 kB), disciplina TDD impecable en todos los tickets aplicables (`T6.1`, `T6.2`, `T6.3`, `T6.6a`, 0 tests relajados), rate limit correcto antes de `query_lock` con poda y privacidad de logs (`--no-access-log`), `docker/app.Dockerfile` no-root UID 1000 con `HF_HUB_OFFLINE=${BAKE_MODELS}` y verificación `sha256` del ONNX calibrado, CI seguro sin secretos, cifras del `README.md` 100 % trazables a `ABLATION.md` y al informe del Space (`p50 21,9 s / p95 24,9 s`), y **0 secretos** en el diff.

Quedan **0 `P0`**, **3 `P1`** (2 `aplicable-directo` y 1 `escalar`) y **3 `P2`** (`aplicable-directo`).

---

## Verificación TDD ticket a ticket (`AGENTS.md §2.D`, `§6.4 Etapa 3`)

| Ticket | Commits (`test` → `feat`) | Salida roja previa | Diff de tests `test..feat` | Valoración |
| :--- | :--- | :---: | :--- | :--- |
| **T6.1** | `68df37a` → `5371f4e` | Sí | **0 cambios** en tests (solo añade JSONs de demo en `frontend/src/demo/`) | Cumple ✅ |
| **T6.2** | `5f3c993` → `934c3ef` | Sí | **0 cambios** en tests | Cumple ✅ |
| **T6.3** | `f8b2f3e` → `a6000e3` | Sí | **0 cambios** en tests | Cumple ✅ |
| **T6.6a** | `39c7adc` → `48152b0` → `914c2c1` | Sí | Ajuste autorizado `48152b0` (añade `--split`/`--mode` en 2 falsos rojos de `argparse`; siguió en rojo `8 failed, 9 passed`) | Cumple ✅ |
| **T6.4, T6.5, T6.7, T6.8** | `5140d99`, `7503b31`–`6270ea3`, `00acac4`, `2d70fff`–`865f15d` | Exentos (`§6.5`) | Infra, CI, gitleaks y docs; validados con CI en verde y smokes reales | Cumple ✅ |

---

## Auditoría cruzada por área

- **Rate limit (`rate_limit.py`, `app.py`, `factory.py`, `contracts/api.py`, UI):** fronteras 4/min y 150/día UTC con reloj inyectable, `threading.Lock`, poda de IPs expiradas y evicción LRU por última marca (`max_ips=10_000`); ejecutado tras validar `QueryRequest` (`422` no consume) y **antes de adquirir `query_lock`** (`app.py:110-124`); `X-Forwarded-For` con `RATE_LIMIT_TRUSTED_PROXIES`; respuesta `RateLimitedResponse` sin IP y logs sin IP ni consulta (`app.py:113`, `app.Dockerfile:88`).
- **Servido del frontend y `docker/app.Dockerfile`:** `unknown_api_path` (`app.py:135-143`) bloquea el fallback HTML en `/api/*` devolviendo 404 JSON; `app.frontend("/", ...)` sirve el SPA; imagen multi-stage no-root UID 1000, `uv sync --frozen --no-dev --no-group eval`, `HF_HUB_OFFLINE=${BAKE_MODELS}`, descarga del ONNX con `ONNX_REPO`/`ONNX_REVISION` fijados y comprobación `sha256sum -c -` contra el hash calibrado (`00b83a14...`), `--workers 1 --no-access-log`.
- **CI (`.github/workflows/check.yml`, `qdrant-keepalive.yml`):** permisos mínimos (`contents: read` y `{}`), sin secretos en `check.yml`, y en `qdrant-keepalive.yml` errores de `curl` a `/dev/null` sin imprimir URL, clave ni cuerpo de respuesta.
- **`eval.run --generator` (`T6.6a`) y cierre D1/D3:** `build_generator_chain` aísla `groq` o `gemini` sin fallback y registra el modelo real en `EvalReport`; D3 cumplido en el Space (`p50 21,9 s ≤ 25 s`, `p95 24,9 s ≤ 35 s`); D1 cerrado con Groq tras 429 en Gemini Free (decisión del usuario documentada en `ADR-006`).
- **Cifras del `README.md` y seguridad:** todas las métricas de Nivel A, Nivel B y latencia del Space coinciden exactas con `eval/reports/ABLATION.md` y `eval/reports/latency_space_bge-int8_k10_20261207.json`. Escaneo de secretos del diff completo: **0 secretos reales**; 4 falsos positivos en `.gitleaksignore` corresponden solo a ficheros de tests.

---

## `P0` (Bloqueantes)

- **Ninguno.**

---

## `P1` (Alto impacto 2027)

### `P1-1` [`aplicable-directo`] — `scripts/deploy_space.sh` ejecuta `source .env` con `set -a`, exponiendo todos los secretos locales al subproceso
- **Ubicación:** `scripts/deploy_space.sh:137-142`
- **Problema:** La cabecera del script (`scripts/deploy_space.sh:15-16`) declara que el script nunca lee los secretos del Space (`QDRANT_API_KEY`, `GROQ_API_KEY`, etc.), pero `. ./.env` con `set -a` **ejecuta `.env` como código shell** y exporta todas sus variables al subproceso `uv run hf upload` (además de fallar si algún valor en `.env` tiene espacios sin comillas).
- **Cambio exacto:** sustituir `set -a; . ./.env; set +a` por una lectura estricta solo de la línea `HF_TOKEN=` sin ejecutar `.env`, por ejemplo:
  ```bash
  if [[ -z "${HF_TOKEN:-}" && -f .env ]]; then
      HF_TOKEN="$(sed -nE 's/^HF_TOKEN=["'\'']?([^"'\''#]+)["'\'']?.*$/\1/p' .env | tail -n 1 | tr -d '[:space:]')"
      export HF_TOKEN
  fi
  ```

### `P1-2` [`aplicable-directo`] — `scripts/measure_space_latency.py` incluye el `sleep` de `429 Retry-After` dentro de `wall_ms`
- **Ubicación:** `scripts/measure_space_latency.py:54-59, 81-83`
- **Problema:** `t0 = time.perf_counter()` se toma antes de `_post()`, que duerme `Retry-After + 1` segundos si recibe un `429`. Si el script se ejecuta contra el Space con el límite activo (como sugiere `docs/DESPLIEGUE.md:49`), `wall_ms` incluirá esperas de rate limit (15–60 s) y distorsionará el resumen `wall` (`p50_ms`/`p95_ms`) del informe JSON.
- **Cambio exacto:** medir el tiempo de la petición efectiva dentro de `_post()` (reiniciando `t0 = time.perf_counter()` en cada intento antes de `client.post(...)` y devolviendo `(resp, wall_ms)`), excluyendo las pausas `time.sleep(...)` por `429`.

### `P1-3` [`escalar`] — `ADR-004` (revisión de la Fase 6) sigue redactado para la v2 sin backend público y sin el resultado real de D3
- **Ubicación:** `docs/adr/ADR-004-reranker-backend-y-latencia.md:204-213` *(ruta protegida: `docs/adr/`, §3.1)*
- **Problema:** `ADR-004:205-208` dice *"al no haber backend público (ADR-006), el SLO de la demo (p50 ≤ 25 s, p95 ≤ 35 s) se mide en un runner de GitHub `ubuntu-latest`"*, lo que contradice `ADR-006:55` (v3, demo en vivo en HF PRO) y el resultado real ya medido en `T6.6` (`p50 21,9 s`, `p95 24,9 s` en el Space `cpu-basic`). Dado que `README.md:98` enlaza `ADR-004` al abrir el repositorio al público, conviene dejarlo coherente antes del merge.
- **Cambio exacto:** actualizar `ADR-004:205-213` para reflejar que el hardware de referencia fue el propio HF Space `cpu-basic` (2 vCPU, `ADR-006` v3) y añadir el resultado de D3 (`p50 21,9 s`, `p95 24,9 s` sobre 56 casos de `test` en `eval/reports/latency_space_bge-int8_k10_20261207.json`, dentro del SLO → se mantiene `bge-reranker-v2-m3` onnx-int8 `top-k=10`, `max_length=512`).

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`backend/src/finrag/api/rate_limit.py:67-74`): comprobar el tope diario (`self._daily_count >= self.per_day`) antes que el límite por minuto (o devolver `max` de ambos `retry_after_s`). Si el cupo diario está agotado y una IP también agotó sus 4/min, hoy devuelve `Retry-After` de ≤ 60 s en lugar de los segundos hasta medianoche UTC, provocando un reintento inútil en la UI.
- **`P2-2` [`aplicable-directo`]** (`README.md:143-157`): añadir en *Limitaciones conocidas* una viñeta breve sobre el comportamiento conservador de `openai/gpt-oss-20b` (`llm_declined` en algunas preguntas abiertas; Gemini Free devolvió 429 al intentar evaluarlo en D1) y el riesgo de suspensión de Qdrant Cloud Free tras 1 semana sin uso (mitigado con ping semanal).
- **`P2-3` [`aplicable-directo`]** (`README.md:135`): fijar `--revision c92dcdeab75fffba9bbdb773ef3c30e658bd7e68` en el comando `uv run hf download JLCorchero/bge-reranker-v2-m3-onnx-int8 ...` para garantizar reproducibilidad exacta del artefacto calibrado con `τ = 0,1212` también en local.

---

## Preguntas de desafío para Opus 5.5

1. **Caducidad del cron de GitHub Actions tras 60 días sin commits (`qdrant-keepalive.yml`):** GitHub desactiva automáticamente los workflows `schedule` en repositorios públicos tras 60 días sin actividad; si eso ocurre, Qdrant Cloud Free se suspenderá a los 7 días y se borrará a las 4 semanas. ¿Dejamos una nota breve en `docs/DESPLIEGUE.md` (sección *Operación*) recordando revisar o reactivar el workflow en la pestaña *Actions* antes de procesos de selección largos?
2. **`llm_primary` vs `llm_active_provider` en `/api/health` (`FASE_6_ENTREGABLE.md:47`):** hoy el Space muestra `llm_primary: "gemini-3.8-flash"` y `llm_active_provider: "groq"` cuando `PROVIDER_ORDER=groq,openrouter`. No rompe ningún contrato, pero puede confundir a un revisor técnico que inspeccione `/api/health`; ¿merece la pena alinear la variable `LLM_PRIMARY` o documentarlo en `docs/DESPLIEGUE.md` como comportamiento esperado de configuración?
3. **Caso `ADV-003` con `llm_ms: 1.44 ms` en `latency_space_bge-int8_k10_20261207.json:45`:** en la medición de 56 casos del Space, `ADV-003` devolvió `llm_ms = 1,44 ms` (frente a ~1,2 s de mediana en el resto), lo que sugiere un acierto de caché o respuesta ultrarrápida puntual (sin afectar a p50 ni p95, ya que es 1 de 46 casos). ¿Confirmaste que el Space corrió con `LLM_CACHE_DIR` vacío o si `ADV-003` coincidió con algún warmup/caché en disco?
