# Fase 6 — Plan de tickets (CI, demo pública y README)

- **Rama:** `fase-6-ci-deploy` · **Protocolo:** SDD + TDD, Core v2.3.1 (AGENTS.md §6) · **Spec:** `SPEC.md`
- **Estado:** v3 (2026-12-07). Historia: v1 → Neon ronda 1 `BLOQUEADO` (los Spaces Docker de HF exigen plan de pago) →
  v2 (demo estática, ronda 2 `APROBADO CON CONDICIONES`) → el usuario sube el tope a **≤ 15 €/mes** para una demo en vivo
  (propuesta conjunta Opus + Neon, aprobada) y elige **HF PRO** tras verificar tarifas. Pre-revisión de la v3:
  `APROBADO CON CONDICIONES` (0 P0; P1-V3-1 a P1-V3-3 y P2 integrados, P2-V3-1 rechazado con motivo).
- **Hecho:** T6.0 (`f1f2ea1`, se enmienda en T6.0b) y T6.1 grabador (`68df37a` rojo, `5371f4e` verde), que se conserva
  como regresión de contrato y respaldo.
- **Implementadores:** A = Haiku 5.5 (subagente) · B = GPT-6 Luna (OpenCode, worker de Orca).
- **TDD:** estricto en T6.2 (rate limit) y en `create_app` (T6.3). Dockerfile, CI y despliegue, exentos (§6.5).

## Decisiones
### Del usuario (2026-12-07)
- **D0 · Presupuesto y despliegue.** El producto local sigue a **0 €** (invariante de reproducibilidad: `docker compose`
  + free tier). La **demo pública** tiene un tope de **≤ 15 €/mes con IVA**:
  - **HF PRO (9 $/mes)** → Space Docker en `cpu-basic` (2 vCPU, 16 GB, se duerme a las 48 h sin visitas). Tarifas
    verificadas el 2026-12-07: Hetzner subió en junio (CPX31/CCX13 ≈ 43–63 €/mes; CX43 ≈ 20 € con IVA y de
    disponibilidad dudosa); un VPS de 16 GB por debajo de 15 € solo con vCPU compartidas y precios de promoción.
  - **Qdrant Cloud Free** (1 GB, sin tarjeta) para el índice de la demo (1.523 puntos: 1.688 chunks menos los 165
    considerandos excluidos desde la Fase 2), como preveía ADR-001. Se suspende tras 1 semana sin uso y se borra a las
    4 semanas, sin despertar con tráfico: mitigación en D10.
  - **LLM de pago con tope duro** y sin uso de datos para entrenar (ver D8). El resto sigue a 0 €.
- **D1 · LLM primario: medir y decidir** (regla de ADR-006, sin cambios): Gemini si Citation Recall ≥ 0,800, Citation
  Precision ≥ 0,800, Faithfulness ≥ 0,860, Abstention F1 e2e ≥ 0,835 y menos `llm_declined` que B4; si no, Groq.
- **D2 · Límite por IP + tope diario: recuperado** (diseño v1 + P1-3 de Neon).
- **D3 · Latencia** medida **en el propio Space** (misma clase de hardware que el runner de la rev. de ADR-004); regla
  sin cambios. D3 antes que D1.
- **D4 · Repo público al cierre** tras gitleaks; el usuario cambia la visibilidad.

### Propuestas de Opus (para Neon)
- **D5 · Imagen única** `docker/app.Dockerfile` (multi-stage Node → Python `uv sync --frozen --no-dev`), UID 1000,
  puerto 7860 (`app_port`), `uvicorn --factory … --workers 1`, `HF_HOME` propio del usuario 1000.
  - `ARG BAKE_MODELS=1`: en el Space descarga bge-m3 y el reranker con revisión fijada, deja el ONNX INT8 listo en
    build; `ENV HF_HUB_OFFLINE=${BAKE_MODELS}` (offline estricto en el Space; en local, con `BAKE_MODELS=0`, la primera
    ejecución puede descargar a la caché); en CI se construye con `BAKE_MODELS=0` (sin descargas).
  - Incluye `docs/corpus/catalog.yaml`, `eval/config/` y los informes FINAL del manifiesto; nunca `.env` ni `data/raw`.
  - El mismo Dockerfile sirve para la ejecución local (servicio `app` del compose, modelos montados).
- **D6 · Frontend servido por FastAPI** con `app.frontend("/", directory=…)` si existe el build (FastAPI 0.165.2).
- **D7 · Rate limit:** 4 consultas/min por IP y 150/día en total (env).
  - Se comprueba tras validar `QueryRequest` (422 no consume) y **antes de adquirir `query_lock`** (429 inmediato).
  - Poda de IPs con ventana caducada y tope de entradas con evicción.
  - IP del cliente: entrada de `X-Forwarded-For` según `RATE_LIMIT_TRUSTED_PROXIES` (por defecto 1 = la última);
    sin cabecera, la IP del socket. El formato real en HF se verifica en T6.5.
  - Estado en memoria (un worker); solo cuenta `POST /api/query`; ni la IP completa ni la consulta van al log.
- **D8 · Tope duro del LLM:** créditos **prepagados** (p. ej. OpenRouter con política de datos sin entrenamiento) o
  proveedor con límite de gasto que corte el servicio; los presupuestos que solo alertan (p. ej. Google Cloud Budgets)
  no cuentan como tope. Proveedor y modelo concretos se fijan tras D1; el tope (≤ 2 €/mes) y la política de datos se
  documentan en ADR-006. Al agotarse, el sistema se abstiene con `provider_error` (comportamiento ya cubierto).
  Si D1 adopta Gemini y Google AI Studio no ofrece tope prepagado, en la demo se sirve vía OpenRouter con créditos.
- **D9 · Despliegue manual con script reproducible** (`scripts/deploy_space.sh` o equivalente): ensambla en un
  directorio temporal el contexto que necesita `docker/app.Dockerfile` (`pyproject.toml`, `uv.lock`, `backend/`,
  `frontend/` sin `node_modules`, `docs/corpus/catalog.yaml`, `eval/config/` e informes FINAL del manifiesto), copia ese
  Dockerfile como `Dockerfile` raíz y un `README.md` del Space (`sdk: docker`, `app_port: 7860`,
  `startup_duration_timeout: 30m`), y lo sube con `huggingface_hub` o `git push`. Secretos solo en *Settings → Secrets*.
  Sin CD automático en la v1. **Ajuste en T6.5:** el repo de un Space admite 1 GB, así que el ONNX INT8 (1,3 GB) se
  publica en el repo de modelo público `JLCorchero/bge-reranker-v2-m3-onnx-int8` (decisión del usuario) y el build lo
  descarga fijando la revisión y verificando el sha256 calibrado.
- **D10 · Qdrant Cloud activo:** workflow programado de GitHub Actions (semanal, gratis) que hace un `count` contra la
  colección con `QDRANT_URL`/`QDRANT_API_KEY` como secretos del repo, y protocolo documentado de reactivación (consola de
  Qdrant + `make index-cloud` si se hubiera borrado). Alternativa descartada por ahora: Qdrant embebido en el Space
  (obliga a validar que el modo local reproduce el ranking del servidor y a subir el índice como artefacto).

## Tickets
| # | Título | Impl. | Tamaño | Depende de | Carril |
|---|---|---|---|---|---|
| T6.0b | Enmienda: ADR-006 v3, AGENTS.md §1/§6.5, SPEC, MEMORY | Opus | docs | — | completo (rutas protegidas) |
| T6.2 | Rate limit en `POST /api/query` (429 + `Retry-After`) + estado `rate_limited` en la UI | B | ~250 | T6.0b | completo, TDD |
| T6.3 | `app.frontend()` en `create_app` + `docker/app.Dockerfile` + servicio `app` en compose | B | ~120 + infra | T6.2 | completo; TDD en `create_app` |
| T6.4 | GitHub Actions: `make check` en push/PR + build con `BAKE_MODELS=0` + ping semanal de Qdrant (D10) | A | infra | T6.3 | exento |
| T6.5 | Despliegue: Qdrant Cloud (`make index-cloud`) + Space HF PRO + secretos + tope del LLM | Opus + usuario | infra | T6.3 | exento |
| T6.6 | D3 en el Space → D1 → regrabación de la demo (T6.1) con la config final | Opus | eval | T6.5 | segundo plano |
| T6.6a | `eval.run --generator {groq,gemini}` (D1 medía Groq desde la caché) | Opus | ~40 | T6.5 | rápido, TDD |
| T6.7 | gitleaks + checklist de publicación + repo público (D4) | Opus + usuario | — | T6.6 | — |
| T6.8 | `README.md` Senior + guía local y de despliegue | Opus (README) + A (guías) | docs | T6.6 | — |

T6.2 (modo demo estático) de la v2 queda retirado; el número se reutiliza para el rate limit.

## Criterios de aceptación (resumen; la spec completa va en cada dispatch)
- **T6.2 (TDD):**
  - la consulta 5 de una IP en el minuto → 429 con `Retry-After` entero > 0; la 4 pasa (frontera); otra IP no se ve
    afectada; tras la ventana (reloj inyectable, sin `sleep`) vuelve a pasar;
  - la consulta 151 del día UTC → 429 aunque cada IP esté bajo su límite; se reinicia al cambiar el día (reloj inyectable);
  - con una consulta en curso (lock tomado), una petición sin cupo recibe 429 sin esperar al lock;
  - un 422 no consume cupo; `health` y `eval/summary` nunca devuelven 429;
  - IP según D7: `X-Forwarded-For` con una y varias entradas, `RATE_LIMIT_TRUSTED_PROXIES` = 1 y 2, y sin cabecera;
  - la poda elimina IPs caducadas y el tope de entradas expulsa la más antigua (test con muchas IPs);
  - cuerpo 429 = modelo Pydantic con mensaje fijo en español, sin IP; el log no contiene la IP completa ni la consulta;
  - snapshot OpenAPI y `schema.d.ts` regenerados con la respuesta 429 (`make openapi`; aprobado por el usuario en D2);
  - frontend: estado `rate_limited` con mensaje y cuenta atrás de `Retry-After`; enviar desactivado hasta entonces;
    mismo tick: doble envío tras un 429 no lanza dos peticiones.
- **T6.3:** fallback SPA solo con `Accept: text/html` (`GET /`, ruta de cliente) ; `GET /assets/inexistente.js` → 404;
  `GET /api/no-existe` → 404 JSON; `/api/health` sigue en JSON; sin directorio del build, `GET /` → 404 y la app arranca.
  Imagen: UID 1000, sin `.env`/`data/raw`/`node_modules`; con `BAKE_MODELS=1` arranca con `HF_HUB_OFFLINE=1` sin red a HF.
  Smoke (Opus): `docker compose up` local → `/api/health` 200, `/api/eval/summary` 200 sin filas `incompleta`, UI en el
  navegador, DORA con citas y trampa abstenida.
- **T6.4:** `check` en verde en un PR de prueba (< 15 min, sin secretos ni modelos); build con `BAKE_MODELS=0`;
  ping de Qdrant programado y ejecutable a mano (`workflow_dispatch`), sin imprimir la URL ni la clave; el benchmark no
  cambia.
- **T6.5:** 1.523 puntos en Qdrant Cloud con alias `finrag_chunks`; el Space responde `/api/health` con reranker y τ
  esperados; DORA con citas y trampa abstenida; despliegue hecho con el script de D9; arranque en frío medido; formato real de `X-Forwarded-For` comprobado (sin registrar IPs);
  tope del LLM configurado y probado (agotarlo da `provider_error`, no un 500); hardware `cpu-basic` (sin cargos extra).
- **T6.6:** latencia con ≥ 20 consultas de `test` contra el Space, espaciadas para respetar el rate limit (o con el
  límite elevado por env durante la medición) y con el LLM sin caché; D3 y D1 por sus reglas; configuración servida =
  fila publicada (0 `incompleta`, `test_config_consistency.py` en verde); demo regrabada; si se elevó el rate limit
  para medir, se restaura a 4/min y 150/día y se comprueba un 429 real.
- **T6.7:** gitleaks con 0 hallazgos reales; `.env` y `docs/DIARIO_TECNICO.md` nunca en el historial.
- **T6.8:** README con problema, arquitectura, ablation (enlazada a `ABLATION.md`), decisiones, coste real de la demo,
  limitaciones, ejecución local en un comando y enlace al Space; sin cifras que no salgan de un informe.

## Riesgos y fuera de alcance
- **Latencia en `cpu-basic`** (2 vCPU): ~20–25 s esperados; regla de D3. Arranque en frío tras dormir: lo gestiona HF.
- **Smoke de capa 1 fuera del CI automático** (modelos + índice): local y en T6.6 (enmienda de §6.5 ya hecha).
- **Suspensión de Qdrant Cloud Free:** D10; si el ping falla, la demo responde 503 y se reactiva según el protocolo.
- **Cambios de tarifas** (HF, LLM): el ADR fija el tope; si se supera, se vuelve a la vía 0 € (demo grabada de T6.1).
- **Fuera de alcance:** `finrag-mcp`, streaming, autenticación, Phoenix público, CD automático, vídeo.

## Trazabilidad de la pre-revisión de Neon
- Ronda 1: P0-1 → D0 (HF PRO dentro del tope); P1-1 → D1 y D3; P1-2 → D5 (`BAKE_MODELS`, `--workers 1`, configs,
  offline); P1-3 → D7; P1-4 → §6.5 enmendado en T6.0; P2-1 → T6.3; P2-2 → T6.6; P2-3 → T6.0b.
- Ronda 2: P1-R2-1 (`base` de Pages) y P2-R2-1 (instantánea) ya no aplican (sin Pages ni modo demo); P2-R2-2 → D5
  (`HF_HOME`).
- Plan v3: P1-V3-1 (suspensión de Qdrant Cloud) → D10 y T6.4; P1-V3-2 (`HF_HUB_OFFLINE`) → D5; P1-V3-3 (contexto del
  Space) → D9; P2-V3-2 → D8 y ADR renombrado a `ADR-006-despliegue-demo-y-ci.md`; P2-V3-3 → T6.6.
  **P2-V3-1 rechazado:** 1.523 es el número correcto de puntos indexados (1.688 chunks − 165 considerandos, D4 de la
  Fase 2); 1.688 es el número de chunks. Se aclara en D0.
  Preguntas: (1) → D10; (2) HF espera hasta `startup_duration_timeout` y el `lifespan` carga los modelos antes de abrir
  el puerto: se mide el arranque en frío en T6.5; (3) X-Forwarded-For: prueba de cupo con dos redes (wifi y datos
  móviles) sin registrar IPs ni endpoints de depuración.

## Addendum · T6.9 — Primera impresión de la demo (aprobado por el usuario el 2026-12-08)
Ticket de frontend, sin cambios en la API ni en el contrato OpenAPI. Carril completo; TDD estricto en la lógica de estado
y en la selección de cifras; la maquetación (franja, insignia) con humo, `tsc` y `build`. Implementador B (Luna).

**Criterios de aceptación:**
1. **Grabaciones como fuente instantánea.** `frontend/src/lib/recordings.ts` carga `frontend/src/demo/responses.json` con
   `import()` dinámico (nunca en el chunk inicial), una sola vez (promesa cacheada), y expone
   `getRecordedResponse(promptId): Promise<FinRAGResponse | null>` y `RECORDED_AT` (de `generated_at`). Si el import falla,
   devuelve `null` sin lanzar. Cada `EXAMPLE_PROMPTS` lleva el `id` de `frontend/src/demo/prompts.json` y la misma
   `query` (test que lo compruebe para los 6).
2. **Estado.** `QueryState` `answered`/`abstained` admite `recorded?: { recordedAt: string }`. Eventos nuevos:
   - `SHOW_RECORDED { response, recordedAt }`: desde cualquier estado (incluido `loading`) pasa a `answered`/`abstained`
     con `recorded`; un `SUCCESS`/`FAILURE` tardío de la consulta en vivo previa se descarta (mismo `requestSeq` ya no
     vale).
   - `PRELOAD { response, recordedAt }`: igual, pero **solo desde `idle`**; en cualquier otro estado no cambia nada.
   - `SUBMIT` desde un estado grabado pasa a `loading` normal (sin `recorded`).
3. **Hook.** `useFinRAGQuery` expone `showRecorded(response, recordedAt)` (aborta la petición en curso y libera el
   espejo de `requestSeq`) y `preload(response, recordedAt)`. Casos de mismo tick: `submit` seguido de `showRecorded`
   en el mismo tick deja el estado grabado y la respuesta en vivo que llega después no lo pisa; `preload` que resuelve
   después de un `submit` no pisa el `loading`.
4. **Al abrir.** `App` llama a `preload` con la grabación de `dora-tlpt`; la primera cita queda seleccionada en el
   Inspector. Si la carga falla, la app arranca en `idle` como hoy.
5. **Ejemplos.** Pulsar un chip de ejemplo con grabación disponible muestra la grabación (sin llamar a la API, también
   durante la cuenta atrás de un 429). Sin grabación, consulta en vivo como hoy. Una pregunta **escrita o enviada desde el
   textarea nunca sale de la grabación**, aunque el texto coincida con un ejemplo.
6. **Transparencia.** Con estado grabado se ve siempre la insignia «Respuesta grabada del sistema real · 7 dic 2026»
   (fecha formateada desde `RECORDED_AT`, `es-ES`) y el botón «Repetir en vivo (~20 s)», que lanza la consulta real con
   la misma pregunta (deshabilitado durante la cuenta atrás de un 429). Sin estado grabado no aparecen.
7. **Etapas.** `STAGE_LABELS.rerank` = «Reranker local en CPU (~18 s)…»; umbrales de `stageForElapsed` según la latencia
   medida en el Space: retrieval 0–3 s, rerank 3–20 s, llm 20–23 s, verifier ≥ 23 s (los tests de umbrales se actualizan
   en la Entrega 1 como cambio de spec autorizado). Se mantiene la nota «El progreso por etapas es estimado».
8. **Franja ejecutiva.** Bajo la cabecera: «{n} normas oficiales · Recall@5 {x} · Abstention F1 {y} · cada cita verificada
   contra el texto recuperado» + enlace/botón a la pestaña Métricas & Ablation. `n` = `NORMA_OPTIONS.length`; `x` =
   `retrieval.recall_at_5` de la fila `final` de nivel A con `nota` «Configuración servida»; `y` = `abstention.f1` de la
   fila `final` de nivel B con esa nota; formato `es-ES` con 3 decimales. Función pura `selectHeadlineMetrics(rows)` con
   tests: fila incompleta, sin fila servida o error de red → la cifra correspondiente se omite (nunca un número fijo en el
   código). Una sola petición a `/api/eval/summary` compartida con `MetricsView` o independiente, a criterio, sin romper
   sus tests.
9. **Coherencia de la grabación** (backend, `backend/tests/demo/test_demo_files.py`): la `config` de `responses.json`
   coincide con `eval/config/tau.json` (`reranker_model`, `reranker_backend` y `tau` del `default`) y toda respuesta que
   llamó al LLM tiene `llm_provider == "groq"`. Si cambia la configuración servida, `make check` falla hasta regrabar.
10. Checklist §6.5: sin `dangerouslySetInnerHTML`, enlaces solo `http(s)`, `<main>` y skip-link intactos; el chunk
    inicial no incluye `responses.json` (test o comprobación del build).
