# Fase 6 — Plan de tickets (CI, demo 0 € y README)

- **Rama:** `fase-6-ci-deploy` · **Protocolo:** SDD + TDD, Core v2.3.1 (AGENTS.md §6) · **Spec:** `SPEC.md`
- **Estado:** v2 pre-revisada por Neon: ronda 1 `BLOQUEADO` (P0-1: los Spaces Docker de HF ya exigen plan de pago) →
  ronda 2 `APROBADO CON CONDICIONES` (0 P0; P1-R2-1 y P2-R2-1/2 integrados).
  El usuario eligió el 2026-12-07 **demo estática + ejecución local completa**. Hallazgos de Neon integrados (ver §Trazabilidad).
- **Implementadores:** A = Haiku 5.5 (subagente) · B = GPT-6 Luna (OpenCode, worker de Orca).
- **TDD:** estricto en la lógica del modo demo, el grabador y `create_app` (T6.1–T6.3). Infraestructura y CI (T6.3
  Dockerfile, T6.4) quedan exentos del ciclo de dos commits (AGENTS.md §6.5) y se validan con su smoke real.

## Decisiones
### Del usuario (2026-12-07)
- **D0 · Despliegue 0 € sin tarjeta: demo estática + local.** Verificado en la documentación de HF: crear un Space
  Docker o Gradio exige plan PRO; los Static Spaces son gratis. El backend necesita ~6–7 GB de RAM y los planes gratuitos
  sin tarjeta dan 512 MB. Por tanto:
  - **Demo pública:** el build de React en *modo demo* en un hosting estático gratuito; reproduce **respuestas reales
    grabadas** del sistema (citas, traza frente a τ, abstenciones) y lo dice en un aviso visible con fecha y `git_sha`.
  - **Sistema completo:** en local con `docker compose up` (Qdrant + app que sirve API y UI), documentado en el README.
  - Enmienda de `AGENTS.md` §1 (línea de despliegue), §6.5 (TDD de la Fase 6 y smoke de CI) y de ADR-002 (despliegue).
- **D1 · LLM primario: medir y decidir.** Nivel B en `test` con `provider_order=gemini,groq,openrouter`, en segundo
  plano y con caché. Regla prerregistrada en ADR-006: se adopta Gemini si Citation Recall ≥ 0,800, Citation Precision
  ≥ 0,800, Faithfulness ≥ 0,860, Abstention F1 e2e ≥ 0,835 y baja el número de `llm_declined` en casos contestables
  frente a la fila servida (B4). Si no, sigue Groq y se documenta.
- **D2 · Límite por IP + tope diario: no aplica.** Sin backend público no se gastan cuotas desde la demo; se retira
  (YAGNI). Si algún día se publica el backend, se recupera el diseño de la v1 de este plan (Neon P1-3 incluido).
- **D3 · Latencia: medir y ajustar con regla,** ahora en hardware de referencia reproducible: runner de GitHub
  `ubuntu-latest` (2 vCPU, como HF `cpu-basic`). Si p50 > 25 s o p95 > 35 s: top-k 10 → 5 y, si no basta, `max_length`
  512 → 384, recalibrando τ solo en `calibration`. Filtro en nivel A (Recall@5 ≥ 0,900 y Abstention F1 capa 1 ≥ 0,740 en
  `test`); **la variante ganadora ejecuta también nivel B** para publicar su fila exacta. Si ninguna cumple, se sirve bge
  int8 tal cual y se documenta. Orden: D3 antes que D1, para no repetir el nivel B dos veces.
- **D4 · Repo público al cierre** tras gitleaks (Docker, sin dependencias nuevas) sobre todo el historial y revisión de
  lo publicado; el usuario cambia la visibilidad tras el informe de Opus.

### Propuestas de Opus (para Neon y el usuario)
- **D5 · Hosting de la demo: GitHub Pages** desplegado desde Actions al hacerse público el repo (gratis en repos
  públicos, sin cuentas nuevas). Alternativa equivalente: HF Static Space (`sdk: static`).
- **D6 · Fuente única de prompts de la demo:** `frontend/src/demo/prompts.json` (los 6 ejemplos actuales, con
  `id` estable). Lo consumen la UI y el grabador; `examples.ts` pasa a leerlo.
- **D7 · Imagen local `docker/app.Dockerfile`:** multi-stage (Node build → Python `uv sync --frozen --no-dev`),
  no-root UID 1000, `uvicorn --factory … --workers 1`, puerto 8000. Modelos **no horneados**: se montan desde
  `data/models` como el contenedor `ml` (imagen ligera, sin descargas en CI). Incluye `docs/corpus/catalog.yaml`,
  `eval/config/` y los informes FINAL del manifiesto. `app.frontend("/", directory=…)` solo si existe el build.
  El servicio `app` fija `HF_HOME` en una ruta montada con permisos para UID 1000 (el volumen `hf_cache` de `ml` es de root).

## Tickets
| # | Título | Impl. | Tamaño | Depende de | Carril |
|---|---|---|---|---|---|
| T6.0 | ADR-006 + rev. ADR-004 (D3) y ADR-002 + enmiendas de AGENTS.md §1/§6.5 + SPEC/MEMORY | Opus | docs | — | completo (rutas protegidas) |
| T6.1 | Grabador de la demo: ejecuta el motor real sobre `prompts.json` y escribe `demo/responses.json` validado | A | ~150 | T6.0 | completo, TDD |
| T6.2 | Modo demo del frontend: fuente de datos grabada, aviso, entrada libre desactivada | B | ~250 | T6.1 | completo, TDD |
| T6.3 | `app.frontend()` en `create_app` + `docker/app.Dockerfile` + servicio `app` en compose | B | ~100 + infra | T6.2 | completo; TDD en `create_app` |
| T6.4 | GitHub Actions: `make check` en push/PR + build y despliegue de la demo en Pages | A | infra | T6.3 | exento |
| T6.5 | Latencia en runner (D3) → experimento D1 → grabación final de la demo | Opus | eval | T6.4 | ejecución larga en segundo plano |
| T6.6 | gitleaks + checklist de publicación + repo público + Pages en línea (D4, D5) | Opus + usuario | — | T6.5 | — |
| T6.7 | `README.md` de nivel Senior (caso de estudio) + guía de ejecución local | Opus (README) + A (guía) | docs | T6.5 | — |

## Criterios de aceptación (resumen; la spec completa va en cada dispatch)
- **T6.1 (grabador, TDD):**
  - `python -m finrag.demo.record` (o equivalente) recorre `prompts.json` con el motor real y escribe un JSON con
    `{generated_at, git_sha, config: {reranker, backend, tau, provider_order}, responses: {id: FinRAGResponse}}`;
  - el mismo comando escribe `demo/eval_summary.json` desde `load_ablation_rows`, validado con
    `TypeAdapter(list[AblationRow])` (sin instantáneas a mano);
  - el fichero se valida en pytest con los modelos Pydantic reales (como los fixtures de la Fase 5); un `id` de
    `prompts.json` sin respuesta grabada, o una respuesta sobrante, hace fallar el test;
  - el grabador falla (sin escribir nada) si alguna respuesta es `provider_error`: no se publica una caída como demo;
  - ninguna clave ni variable de entorno acaba en el JSON (test que busca patrones de clave);
  - los tests usan un motor falso inyectado; la grabación real la hace Opus en T6.5.
- **T6.2 (modo demo, TDD):**
  - con `VITE_DEMO_MODE=1` el cliente nunca llama a `/api/*`: las consultas de ejemplo se resuelven desde el JSON
    grabado y `/api/eval/summary` desde una instantánea en el build; sin la variable, el comportamiento actual no cambia;
  - aviso permanente "Demo con respuestas reales grabadas el <fecha> (`<git_sha>`) · ejecútalo en local para preguntas
    libres" con enlace al README; la entrada libre queda desactivada con una explicación accesible;
  - el estado de carga se conserva (latencia simulada corta y determinista en tests) y las citas e Inspector funcionan
    igual que con la API; mismo tick: doble clic en un ejemplo no duplica la consulta;
  - un `id` sin respuesta grabada muestra un error claro, nunca una respuesta inventada;
  - checklist de §6.5: el bundle no importa `openapi.json` ni ficheros del repo fuera de `frontend/`;
  - `vite.config.ts` lee `base` de `VITE_BASE_PATH` (por defecto `/`) y `index.html` usa rutas relativas
    (`./favicon.svg`): la demo funciona bajo `/<repo>/` en Pages y en `/` servida por FastAPI.
- **T6.3:**
  - con el directorio del build, `GET /` (con `Accept: text/html`) sirve `index.html`, igual que una ruta de cliente
    desconocida (fallback SPA de FastAPI 0.165.2, que solo aplica a `GET`/`HEAD` con `Accept` HTML); `GET
    /assets/inexistente.js` → 404; `GET /api/no-existe` → 404 JSON; `GET /api/health` sigue siendo JSON; sin
    directorio, `GET /` → 404 y la app arranca igual;
  - la imagen corre como UID 1000, no contiene `.env`, `data/`, `node_modules` ni informes no publicados;
  - smoke real (Opus): `docker compose up` desde cero según la guía → `/api/health` 200, `/api/eval/summary` 200 con
    filas `final`, la UI carga en el navegador, una pregunta de DORA responde con citas y la trampa se abstiene.
- **T6.4:** job `check` en verde en un PR de prueba (< 15 min, sin secretos, sin modelos); workflow de Pages separado,
  solo `workflow_dispatch` hasta T6.6 (el repo aún es privado), que construye con `VITE_DEMO_MODE=1` y
  `VITE_BASE_PATH=/${{ github.event.repository.name }}/`; en T6.6 se activa en push a `main`; el benchmark no cambia.
- **T6.5:**
  - latencia de la capa 1 (recuperación + rerank + gate, sin LLM) medida en el runner con los 56 casos de `test`;
    p50/p95 a un JSON en `eval/reports/`; la latencia del LLM se toma de los informes de nivel B, sin caché (`uncached`);
  - D3 y D1 decididas con las reglas de ADR-006/ADR-004; la configuración servida coincide con la fila publicada en
    `/api/eval/summary` (0 filas `incompleta`; `test_config_consistency.py` en verde);
  - grabación final de la demo con esa configuración (Opus, contenedor `ml`).
- **T6.6:** gitleaks con 0 hallazgos reales (falsos positivos justificados); `.env` y `docs/DIARIO_TECNICO.md` nunca en
  el historial; la demo en Pages carga y reproduce los 6 ejemplos.
- **T6.7:** README con problema, arquitectura, ablation (enlazada a `ABLATION.md`), decisiones, limitaciones (incluida
  la demo grabada y por qué), cómo ejecutarlo en local y enlace a la demo; sin cifras que no salgan de un informe.

## Riesgos y fuera de alcance
- **Smoke de capa 1 en CI:** fuera del CI automático (modelos ~1,6 GB + índice); se ejecuta en local (`make
  test-smoke`) y en T6.5; `test_config_consistency.py` sí corre en CI dentro de `make check`. Se enmienda AGENTS.md §6.5.
- **Medir en el runner:** necesita el índice; si reindexar supera el presupuesto del job, se mide solo el rerank sobre
  los candidatos guardados del split (el > 98 % de la latencia) y se documenta.
- **Cuotas de Gemini Free** en D1: segundo plano y reanudable desde la caché.
- **Fuera de alcance:** backend público, `finrag-mcp`, streaming, autenticación, vídeo.

## Trazabilidad de la pre-revisión de Neon (`docs/phases/audits/FASE_6_prerevision_plan.md`)
- **P0-1** (HF Docker de pago): resuelto con D0 (decisión del usuario).
- **P1-1:** suelos de Faithfulness y Citation Precision en D1; la variante ganadora de D3 corre nivel B.
- **P1-2:** sin modelos horneados ni build de imagen pesada en CI (D7); `--workers 1`; configs e informes en la imagen;
  smoke con `/api/eval/summary`.
- **P1-3:** no aplica (D2 retirada con el backend público).
- **P1-4:** enmienda de AGENTS.md §6.5 en T6.0.
- **P2-1:** fallback SPA con `Accept` HTML y casos 404 en T6.3. **P2-2:** latencia de capa 1 en runner + LLM `uncached`.
  **P2-3:** SPEC (puntero al plan) y MEMORY en T6.0; sin respuesta 429 porque D2 no aplica.
- **Preguntas:** (1) alternativa a 0 € → D0; (2) D3 antes que D1; (3) arranque en frío: sin backend público, el
  `lifespan` carga los modelos antes de abrir el puerto y la guía lo indica.
- **Ronda 2:** P1-R2-1 (`base` de Vite para Pages) → T6.2/T6.4; P2-R2-1 (`eval_summary.json` generado) → T6.1;
  P2-R2-2 (`HF_HOME` para UID 1000) → D7; pregunta (Pages con repo privado) → Pages solo manual hasta T6.6.
