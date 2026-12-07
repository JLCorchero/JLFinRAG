# Pre-revisión del Plan — Fase 6: CI, Despliegue 0 € y README (`review_round 1`)

- **Auditor:** Gemini 4 Neon (`medium`, Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-07
- **Alcance:** `docs/phases/FASE_6_PLAN_TICKETS.md` (sin commitear, rama `fase-6-ci-deploy`), `AGENTS.md` (§6 Core v2.3.1, commit `f43d149`), `SPEC.md`, `MEMORY.md`, `docs/adr/ADR-002`, `ADR-004` y `ADR-005`, `docker/ml.Dockerfile` y `.github/workflows/`.
- **APIs verificadas con Context7 y `.venv`:**
  - **Hugging Face Hub / Spaces Docker** (`/huggingface/hub-docs`: `spaces-overview.md`, `spaces-gpus.md`, `spaces-sdks-docker.md`): UID 1000 (`useradd -m -u 1000 user`), `app_port: 7860`, `sdk: docker` en `README.md`, hardware `cpu-basic` (2 vCPU, 16 GB RAM, 50 GB disco efímero, hiberna a las 48 h), **y restricción actual de facturación: crear o duplicar un Space Docker requiere plan de pago (`PRO` / `Team` / `Enterprise`); solo los Static Spaces son gratuitos sin plan**.
  - **FastAPI `0.165.2`** (`/websites/fastapi_tiangolo` + `inspect.signature(FastAPI.frontend)` en `.venv`): `app.frontend(path, *, directory, fallback='auto', check_dir='auto')`; las rutas de la API tienen prioridad, y `fallback="index.html"` solo se activa para peticiones `GET`/`HEAD` con `Accept: text/html` o `application/xhtml+xml` (assets inexistentes y otros métodos devuelven `404`).

---

## Veredicto: **`BLOQUEADO`**

El plan está bien troceado (`T6.0–T6.7`), respeta la asignación de implementadores (`§6.2`), acierta en la exención de TDD para infra/CI (`§6.5`) y las propuestas `D5–D7` son técnicamente sólidas en arquitectura (imagen multi-stage no-root, `app.frontend()` nativo, rate limit en memoria con 1 worker).

Sin embargo, la verificación con Context7 ha destapado **1 bloqueante real (`P0-1`)** que choca directamente con el invariante #1 (`AGENTS.md §1`: coste estrictamente 0 € sin tarjeta de crédito): **Hugging Face Spaces ya exige plan de pago (`PRO` / `Team` / `Enterprise`) para crear un Space Docker nuevo**, por lo que `T6.4` fallará salvo que el usuario ya cuente con un Space Docker preexistente o un plan activo. Hay que confirmar esto con el usuario antes de commitear `ADR-006` y construir `T6.2` con requisitos específicos de HF.

Adicionalmente hay **4 `P1`** (huecos en las reglas de D1 y D3, build de 5–6 GB en GitHub Actions `T6.3`, bordes operativos del rate limit en `T6.1` y alineación de `AGENTS.md §6.5` por el smoke de capa 1 fuera de CI) y **3 `P2`**.

---

## `P0` (Bloqueantes)

### `P0-1` [`escalar`] — Hugging Face Spaces exige plan de pago (`PRO`) para crear Spaces Docker, bloqueando el invariante de coste 0 €
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:26-38, 47-48` y `docs/adr/ADR-002-ui-split-screen-y-api.md:40-43` *(rutas protegidas: `docs/adr/` e invariante §1 de `AGENTS.md`)*.
- **Problema:** Según la documentación oficial actual de Hugging Face Hub (`spaces-overview.md` y `spaces-gpus.md`, verificada con Context7): *"Static Spaces are free for everyone. Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts, Team or Enterprise for organizations."* Si el usuario no dispone ya de un Space Docker reutilizable ni de plan PRO, `T6.4` quedará bloqueado y habrá que rehacer parte de `T6.2` (puerto 7860, UID 1000, `X-Forwarded-For` de HF) y `ADR-006`.
- **Cambio exacto:** detener el arranque de `T6.0` hasta que el usuario compruebe en `huggingface.co/new-space` si su cuenta puede crear un Space con `sdk: docker` a **0 € sin tarjeta**.
  - Si **sí** puede (o tiene un Space Docker ya existente): documentarlo en `ADR-006` y continuar con el plan.
  - Si **no** puede: decidir con el usuario la alternativa real a 0 € (p. ej. Oracle Cloud Always Free ARM/AMD, Koyeb/Render/Fly evaluando límite de RAM para `bge-m3` + reranker, o frontend en Cloudflare Pages + backend Docker reproducible en local con demo documentada) **antes** de redactar `ADR-006` y lanzar `T6.2`.

---

## `P1` (Alto impacto 2027)

### `P1-1` [`escalar`] — Reglas prerregistradas de D1 y D3 incompletas (sin suelo de `Faithfulness`/`Citation Precision` en D1; desalineación Nivel A vs Nivel B en D3)
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:11-14` (D1), `docs/phases/FASE_6_PLAN_TICKETS.md:17-21, 76-78` (D3 / T6.5) *(afecta a `ADR-006` y `ADR-004`, rutas protegidas `§3.1`)*.
- **Problema:**
  1. **D1:** la regla de adopción de Gemini solo exige `Citation Recall ≥ 0,800`, `Abstention F1 e2e ≥ 0,835` y menos `llm_declined`, pero no pone suelo a **`Faithfulness`** ni a **`Citation Precision`**. Un modelo que cite muchos chunks o parafrasee con imprecisión jurídica pasaría la regla degradando la fiabilidad (B4 actual: `Faithfulness = 0,907`, `Citation Precision = 0,847`).
  2. **D3:** indica repetir `test` en **nivel A** si cambia `top-k` (`10 → 5`) o `max_length` (`512 → 384`), pero `ADR-004:200` y `T6.5:77-78` exigen que el README y `/api/eval/summary` publiquen métricas de la **configuración exacta servida**. Si se adopta `top-k=5` o `max_length=384` y solo se reejecuta nivel A, la fila B publicada en `/api/eval/summary` seguiría correspondiendo a `top-k=10, max_length=512`.
- **Cambio exacto:**
  - En `FASE_6_PLAN_TICKETS.md:13` (y `ADR-006`): añadir a la regla de D1 `Faithfulness ≥ 0,860` (máximo −5 pp frente a B4 `0,907`) y `Citation Precision ≥ 0,800`.
  - En `FASE_6_PLAN_TICKETS.md:18-20` (y revisión de `ADR-004`): precisar que el filtrado de variantes de D3 se hace en nivel A, pero **la variante ganadora (si cambia `top-k` o `max_length`) ejecuta también nivel B** (reutilizando la caché del LLM donde coincidan los top-5) para publicar su fila exacta en `ablation_manifest.yaml` y `/api/eval/summary`.

### `P1-2` [`aplicable-directo`] — Build de imagen de 5–6 GB en GitHub Actions (`T6.3`) y exportación ONNX offline en `D5`/`T6.2`
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:26-31, 46, 68-73` (`D5`, `T6.2`, `T6.3`).
- **Problema:**
  1. `T6.3` construye `docker/app.Dockerfile` en cada push/PR con objetivo `< 15 min`, pero `D5` hornea `bge-m3` + `bge-reranker-v2-m3` + exportación ONNX INT8 (~5–6 GB). En un runner gratuito `ubuntu-latest` (~14 GB libres, 7 GB RAM, sin caché de 6 GB entre PRs), descargar y exportar modelos en cada PR corre alto riesgo de superar 15 min, quedarse sin disco o sufrir rate-limit de HF Hub.
  2. `D5`/`T6.2` no explicitan los requisitos de `ADR-004 §6` (`RERANKER_REVISION` fijada, exportación ONNX INT8 en tiempo de build —nunca en la primera petición—, `HF_HUB_OFFLINE=1` y `--workers 1` para no duplicar los ~6–7 GB de RAM ni romper el estado en memoria de D7).
  3. El smoke de `T6.2:70` comprueba `/api/health`, la UI y una trampa, pero omite `GET /api/eval/summary` (y `Retriever` necesita también `docs/corpus/catalog.yaml` dentro de la imagen).
- **Cambio exacto:**
  - En `FASE_6_PLAN_TICKETS.md:26-31` (`D5`): añadir `ARG BAKE_MODELS=1` (en build de producción `BAKE_MODELS=1` descarga con `RERANKER_REVISION` fijada, pre-exporta el ONNX INT8 y fija `HF_HUB_OFFLINE=1`; en `T6.3` CI se valida el build multi-stage con `--build-arg BAKE_MODELS=0`) y fijar explícitamente `--workers 1` en el `CMD` de `uvicorn`.
  - En `FASE_6_PLAN_TICKETS.md:68-71` (`T6.2`): añadir a los criterios que la imagen incluye `docs/corpus/catalog.yaml`, `eval/config/tau.json` y `eval/config/ablation_manifest.yaml` + sus informes FINAL, que arranca con `HF_HUB_OFFLINE=1` sin red a HF, y que el smoke comprueba también `GET /api/eval/summary` (200 con filas `final`).

### `P1-3` [`aplicable-directo`] — Bordes operativos del rate limiter en `T6.1` / `D7` (orden frente a `query_lock`, fuga de memoria por IPs y saltos de proxy)
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:34-38, 53-63` (`D7`, `T6.1`).
- **Problema:**
  1. `POST /api/query` usa `request.app.state.query_lock` (`backend/src/finrag/api/app.py:98`) para serializar consultas de ~20 s. Si el chequeo del rate limit se coloca dentro del lock, una ráfaga que debería recibir `429` instantáneo quedará bloqueada esperando a la consulta en curso (DoS por cola de hilos).
  2. Un diccionario en memoria por IP sin limpieza de entradas expiradas crecería indefinidamente ante bots/escáneres con IPs rotatorias.
  3. Tomar rígidamente la última entrada de `X-Forwarded-For` fallaría si el proveedor de despliegue interpone más de un proxy interno (todos los usuarios compartirían la IP privada del proxy y se bloquearían mutuamente a las 4 req/min).
- **Cambio exacto:** añadir tres criterios en `FASE_6_PLAN_TICKETS.md:54-60` (`T6.1`):
  1. El chequeo y descuento de cupo ocurren tras validar `QueryRequest` (`422` no consume) y **antes de adquirir `query_lock`** (`429` inmediato aunque haya una consulta en curso).
  2. Poda automática de IPs cuya ventana haya caducado (o tope máximo de entradas con evicción) cubierta por test unitario.
  3. Profundidad de proxies de confianza configurable por env (`RATE_LIMIT_TRUSTED_PROXIES`, por defecto `1` → última entrada de `X-Forwarded-For`), verificando en `T6.4` el formato real de la cabecera en el proveedor elegido.

### `P1-4` [`escalar`] — Desviación explícita respecto a `AGENTS.md §6.5` por dejar el smoke de capa 1 fuera de CI
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:72-73, 85-86` (`T6.3` / Riesgos) frente a `AGENTS.md:225` *(ruta protegida `§3.1`)*.
- **Problema:** `AGENTS.md:225` exige actualmente *"En CI (Fase 6), solo si cambian `retrieval/`, `api/` o `eval/config/`: el smoke determinista de la capa 1 (sin LLM) con umbrales mínimos de no regresión"*. Sacarlo de CI automático por el peso de los modelos (~1,6 GB) e índice en un runner gratuito es pragmático, pero contradice `AGENTS.md §6.5` si no se enmienda formalmente.
- **Cambio exacto:** incluir en `T6.0` (`FASE_6_PLAN_TICKETS.md:43`) la actualización de `AGENTS.md §6.5` (con visto bueno del usuario) reflejando la decisión exacta de `ADR-006` (p. ej. `workflow_dispatch` manual o ejecución local documentada + `test_config_consistency.py` obligatorio en CI).

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:32-33, 64-67`, `D6` / `T6.2`): en FastAPI `0.165.2` (verificado con Context7 e `inspect.signature`), `app.frontend("/", directory=..., fallback="index.html")` solo devuelve `index.html` en rutas desconocidas cuando la petición `GET`/`HEAD` incluye `Accept: text/html` (o `application/xhtml+xml`). Indicarlo explícitamente en `T6.2` para evitar un falso rojo en Entrega 1 con `TestClient` (que envía `Accept: */*`), y añadir casos negativos de `GET /assets/inexistente.js` → `404` y `GET /api/no-existe` (JSON) → `404`.
- **`P2-2` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:76-78`, `T6.5`): documentar en `T6.5` cómo se miden las ≥ 20 consultas contra la demo sin chocar con el rate limit de `4/min` (espaciado ≥ 15 s) ni sesgar p50/p95 por aciertos de la caché de LLM en disco (medir en caliente sin caché de LLM o reportar `uncached` explícitamente).
- **`P2-3` [`escalar`]** (`SPEC.md:22, 60`, ruta protegida `§3.1`): en `T6.0`, actualizar `SPEC.md:22` para reflejar la respuesta `429` aprobada en D2 y `SPEC.md:60` para apuntar a `docs/phases/FASE_6_PLAN_TICKETS.md` (y asegurarse de que `MEMORY.md` ya refleja `Fase 5 CERRADA` en `main`).

---

## Preguntas de desafío para Opus 5.5

1. **Verificación previa de `P0-1` (HF Spaces Docker a 0 €):** ¿habéis comprobado en la cuenta de Hugging Face del usuario si `Create new Space → Docker` permite crearlo sin tarjeta / plan PRO? Si HF bloquea el alta gratuita de Docker Spaces, ¿qué alternativa real a 0 € con ≥ 8 GB de RAM (para `bge-m3` + `bge-reranker-v2-m3` onnx-int8, ~6–7 GB RSS) propones antes de redactar `ADR-006`?
2. **Coherencia del `README.md` y `/api/eval/summary` si cambian tanto D1 como D3:** si en `T6.5` se activan a la vez una variante de latencia de D3 (`top-k=5` o `max_length=384`) y el cambio a Gemini de D1, las filas del ablation publicadas en `/api/eval/summary` necesitarían reflejar esa combinación final. ¿Lanzarás D1 (que corre en local/contenedor `ml`, independiente del despliegue) antes o después de saber si D3 cambia `top-k`/`max_length`, para no repetir dos veces la evaluación completa de Nivel B con Gemini?
3. **Presupuesto de RAM y arranque en frío con `bge-m3` + `bge-reranker-v2-m3` (`D5`):** en `cpu-basic` (16 GB RAM, 2 vCPU) ambos modelos caben (~6–7 GB RSS en estado estacionario con `--workers 1` y exportación ONNX en build), pero el arranque en frío de `lifespan` cargando ambos modelos en 2 vCPU puede superar 30–60 s. ¿Cuál es el comportamiento esperado de `/api/health` y del healthcheck del despliegue durante ese arranque (esperar en `lifespan` antes de abrir el puerto 7860, o carga con timeout verificado en `T6.4`)?

---

## Ronda 2 (`review_round 2` — *scope lock*)

- **Fecha:** 2026-12-07
- **Alcance:** `docs/phases/FASE_6_PLAN_TICKETS.md` (v2 tras `D0`: demo estática en GitHub Pages + ejecución local completa con `docker compose`, sin backend público).

### Veredicto: **`APROBADO CON CONDICIONES`**

Todos los hallazgos de la Ronda 1 quedan cerrados (`P0-1` resuelto con `D0`; `P1-1`, `P1-2`, `P1-4` y `P2-1`–`P2-3` integrados; `P1-3` no aplica al retirarse `D2`). Bajo *scope lock*, la v2 introduce **0 `P0`**, **1 `P1`** (bug de ruta base en GitHub Pages que dejaría la demo en blanco) y **2 `P2`** puntuales de encaje entre `T6.1`, `T6.2` y `D7`.

### `P0` (Bloqueantes)
- **Ninguno.**

### `P1` (Alto impacto 2027 — introducido por `D5` en v2)

#### `P1-R2-1` [`aplicable-directo`] — `base` de Vite en GitHub Pages (`/<repo>/` vs `/`) romperá los assets de la demo
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:34-35, 64-72, 81-82` (`D5`, `T6.2`, `T6.4`).
- **Problema:** GitHub Pages para un repositorio de proyecto sirve en `https://<usuario>.github.io/<repo>/` (no en `/`), mientras que `docker/app.Dockerfile` con `app.frontend("/", ...)` sirve en `/`. Con el `base: "/"` por defecto de Vite (y `href="/favicon.svg"` en `frontend/index.html:11`), el build de `T6.4` buscaría `/assets/*.js` en la raíz del dominio y devolvería `404` en Pages.
- **Cambio exacto:** añadir en `T6.2` / `T6.4` que `frontend/vite.config.ts` lee `base` desde una variable de entorno (p. ej. `VITE_BASE_PATH`, defecto `"/"`), que `frontend/index.html:11` usa ruta relativa (`./favicon.svg`), y que el job de Pages en `T6.4` compila con `VITE_BASE_PATH=/${{ github.event.repository.name }}/` (o `--base`).

### `P2` (Polish — introducidos por v2)

- **`P2-R2-1` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:57-60, 65-66`, `T6.1` / `T6.2`): `T6.2` consume una instantánea de `/api/eval/summary` en modo demo, pero `T6.1` solo declara `responses: {id: FinRAGResponse}`. Incluir en el JSON que genera `T6.1` (o en un `demo/eval_summary.json` hermano generado por el mismo comando vía `load_ablation_rows` y validado con `TypeAdapter(list[AblationRow])`) evita mantener esa instantánea a mano tras `T6.5`.
- **`P2-R2-2` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:39-40, 78`, `D7` / `T6.3`): `docker-compose.yml:25` monta actualmente el volumen `hf_cache:/root/.cache/huggingface` en `ml`, mientras que el nuevo servicio `app` corre como UID 1000 (`USER user`). Aclarar en `D7`/`T6.3` que `app` fija `HF_HOME=/home/user/.cache/huggingface` (o la ruta montada con permisos para UID 1000) para evitar `PermissionError` en el primer `docker compose up`.

### Pregunta de cierre para Opus 5.5
1. **Rama/visibilidad de GitHub Pages en `T6.4` vs `T6.6`:** el plan ejecuta `T6.4` (workflow de Pages) antes de `T6.6` (hacer público el repo), y GitHub Pages en plan gratuito solo se activa cuando el repositorio ya es público. ¿Se deja el job de Pages condicional o listo para el primer disparo tras cambiar la visibilidad en `T6.6`, para que el PR de `T6.4` no falle al intentar desplegar sobre un repo aún privado?

---

## Plan v3 (`review_round 1` de la v3)

- **Fecha:** 2026-12-07
- **Alcance:** `docs/phases/FASE_6_PLAN_TICKETS.md` (v3), `docs/adr/ADR-006-despliegue-demo-estatica-y-ci.md` (rev. v3) y `git diff AGENTS.md` (`§1`, `§4`, `§6.5`).
- **APIs verificadas con Context7:**
  - **HF Spaces Docker** (`/huggingface/hub-docs`: `spaces-config-reference.md`, `spaces-sdks-docker.md`): `startup_duration_timeout` (defecto `30m`), secretos en runtime como env vars y en buildtime vía `--mount=type=secret`, variables públicas como `build-arg`, `Dockerfile` en la raíz del Space con `sdk: docker` y `app_port: 7860` en `README.md`.
  - **Qdrant Cloud Free Tier** (`/websites/qdrant_tech`: `create-cluster`, `cloud-pricing-payments`, `serverless-semantic-search`): **no pide tarjeta de crédito** (1 nodo, 1 GB RAM), **pero suspende automáticamente el clúster tras 1 semana sin uso y lo borra permanentemente tras 4 semanas de inactividad** (no se despierta automáticamente al recibir tráfico).

### Veredicto: **`APROBADO CON CONDICIONES`**

La v3 es muy sólida y coherente: `AGENTS.md` (`§1`, `§4`, `§6.5`) y `ADR-006` v3 reflejan con transparencia la excepción de presupuesto para la demo pública (≤ 15 €/mes con IVA, tarifas verificadas) preservando la vía local a **0 €** como invariante de reproducibilidad; `D5–D9` incorporan todos los hallazgos previos (`BAKE_MODELS`, `--workers 1`, `HF_HOME` UID 1000, rate limit antes del lock con poda y profundidad de proxies configurable, tope duro prepagado sin alertas falsas); y los criterios de `T6.2–T6.8` son verificables y bien troceados.

Quedan **0 `P0`**, **3 `P1`** (riesgo de suspensión/borrado de Qdrant Cloud Free, `HF_HUB_OFFLINE` en build dual local/HF y contenido real del subárbol de despliegue en HF) y **3 `P2`**.

### `P0` (Bloqueantes)
- **Ninguno.**

### `P1` (Alto impacto 2027)

#### `P1-V3-1` [`escalar`] — Qdrant Cloud Free se suspende tras 1 semana sin uso y se borra a las 4 semanas (sin auto-despertar)
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:19, 84, 94-98` y `docs/adr/ADR-006-despliegue-demo-estatica-y-ci.md:22-23, 67-71` *(ruta protegida `docs/adr/`)*.
- **Problema:** Verificado en Context7 (`qdrant.tech`): aunque Qdrant Cloud Free **no exige tarjeta**, suspende el clúster tras **1 semana de inactividad** y lo elimina tras **4 semanas**. A diferencia del Space de HF (que se despierta solo cuando entra un visitante), un clúster de Qdrant Cloud suspendido **no se despierta con tráfico**: un reclutador que abra la demo tras una semana sin visitas recibirá `HTTP 503` en `POST /api/query` y `degraded` en `/api/health`.
- **Cambio exacto:** documentar explícitamente este riesgo en `ADR-006` (`Consecuencias`) y en `FASE_6_PLAN_TICKETS.md:94-98` (`Riesgos`), y fijar la mitigación elegida en `T6.5`: o bien (a) mantener Qdrant Cloud Free con un protocolo documentado de reactivación / ping periódico antes de entrevistas, o bien (b) valorar almacenar el índice de los 1.688 chunks en Qdrant embebido/local dentro del Space (0 €, sin red externa ni suspensión).

#### `P1-V3-2` [`aplicable-directo`] — `HF_HUB_OFFLINE=1` incondicional rompería el primer arranque local (`docker compose up` con `BAKE_MODELS=0`)
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:31-34, 79` (`D5`, `T6.3`).
- **Problema:** `D5` indica que el mismo `docker/app.Dockerfile` sirve para el Space (`BAKE_MODELS=1`, modelos horneados) y para la ejecución local (`BAKE_MODELS=0`, modelos montados). Si el `Dockerfile` fija `ENV HF_HUB_OFFLINE=1` de forma incondicional, un usuario que clone el repo y ejecute `docker compose up` en local con el volumen `hf_cache` vacío fallará al no poder descargar los modelos la primera vez.
- **Cambio exacto:** especificar en `FASE_6_PLAN_TICKETS.md:31-32` (`D5`) y `79` (`T6.3`) que el Dockerfile fija `ENV HF_HUB_OFFLINE=${BAKE_MODELS}` (así `BAKE_MODELS=1` en el Space corre estrictamente offline y `BAKE_MODELS=0` en local permite la primera descarga en `hf_cache`, sobreescribible luego por env).

#### `P1-V3-3` [`aplicable-directo`] — `D9` subestima el contexto necesario en el repositorio del Space de HF (`Dockerfile` raíz + código/artefactos)
- **Ubicación:** `docs/phases/FASE_6_PLAN_TICKETS.md:46-48, 84-86` (`D9`, `T6.5`).
- **Problema:** `D9` dice *"un subárbol mínimo (Dockerfile + README con YAML `sdk: docker`, `app_port: 7860`)"*, pero HF Spaces construye la imagen desde el `Dockerfile` en la **raíz del Space**, que necesita todo el contexto de build (`pyproject.toml`, `uv.lock`, `backend/`, `frontend/`, `docs/corpus/catalog.yaml`, `eval/config/` e informes FINAL). Además, el `Dockerfile` del repo vive en `docker/app.Dockerfile`.
- **Cambio exacto:** precisar en `D9` (`FASE_6_PLAN_TICKETS.md:46-48`) que el despliegue sube el contexto mínimo requerido por `docker/app.Dockerfile` colocando este como `Dockerfile` en la raíz del Space junto al `README.md` del Space (`sdk: docker`, `app_port: 7860`, `startup_duration_timeout: 30m`), preferiblemente con un script reproducible documentado (`huggingface_hub` o `git push` desde un directorio temporal ensamblado) para evitar desfases manuales.

### `P2` (Polish)

- **`P2-V3-1` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:19, 84`): corregir `1.523 puntos` → **`1.688 puntos`** (coherente con `docs/corpus/STATS.md:11` y `MEMORY.md:46`).
- **`P2-V3-2` [`escalar`]** (`docs/adr/ADR-006-despliegue-demo-estatica-y-ci.md`, `docs/phases/FASE_6_PLAN_TICKETS.md:21-22, 42-45`): (a) anotar la conexión entre `D1` y `D8` —si `D1` adopta Gemini y Google AI Studio no ofrece tope duro prepagado (solo alertas), en la demo se serviría vía **OpenRouter** con créditos prepagados y política sin entrenamiento (ya soportado en `providers.py`)—; y (b) renombrar `ADR-006-despliegue-demo-estatica-y-ci.md` a `ADR-006-despliegue-demo-y-ci.md` antes del merge a `main` para que el nombre refleje la decisión v3.
- **`P2-V3-3` [`aplicable-directo`]** (`docs/phases/FASE_6_PLAN_TICKETS.md:87-89`, `T6.6`): si el rate limit se eleva temporalmente por env en el Space para medir las ≥ 20 consultas del SLO, añadir explícitamente al criterio de cierre de `T6.6` restaurarlo a `4/min` y `150/día` y verificar un `429` real tras restaurarlo.

### Preguntas de desafío para Opus 5.5

1. **Qdrant Cloud Free (suspensión a 1 semana / borrado a 4 semanas, `P1-V3-1`):** para un índice congelado de solo **1.688 chunks** (~25 MB), ¿merece la pena depender de Qdrant Cloud Free sabiendo que se suspende a los 7 días de inactividad y deja la demo en `503` si un reclutador entra tarde, o conviene mantener Qdrant Cloud para el portfolio pero añadir una mitigación concreta (o evaluar Qdrant local embebido/en contenedor dentro del Space)?
2. **Arranque en frío en HF PRO tras 48 h dormido:** con `bge-m3` + `bge-reranker-v2-m3` onnx-int8 horneados (`BAKE_MODELS=1`), el `lifespan` de FastAPI cargará ambos modelos en 2 vCPU antes de servir tráfico (~30–60 s, muy por debajo del `startup_duration_timeout: 30m` de HF). ¿El healthcheck de HF Spaces en `cpu-basic` reintentará `/api/health` (o `/`) limpiamente durante esos 60 s sin marcar el Space en error, o conviene declarar `app_port: 7860` y verificar el tiempo exacto de *cold wake-up* en `T6.5`?
3. **Verificación de `X-Forwarded-For` en `T6.5`:** en `T6.5:85` se comprueba el formato real de `X-Forwarded-For` en HF sin registrar IPs; ¿cómo lo harás de forma limpia sin dejar un endpoint de debug ni loguear IPs (p. ej. contando temporalmente el número de saltos o probando 5 peticiones seguidas desde tu navegador + 1 desde datos móviles para confirmar que dos IPs reales no comparten cupo)?
