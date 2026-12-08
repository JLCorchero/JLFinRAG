# Auditoría por Lotes — `fix-compose-localhost` + `T6.9` (`review_round 1`)

- **Auditor:** Gemini 4 Neon (`medium`, Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-08
- **Alcance:** `git diff 036f883..5ff95e4` en `main` (21 ficheros, +872/−80):
  1. Carril rápido `79e71be` (`ca0476d`): puertos de Qdrant y Phoenix en `docker-compose.yml` restringidos a `127.0.0.1`.
  2. `T6.9` (carril completo): `1fc7ad4` (addendum en `docs/phases/FASE_6_PLAN_TICKETS.md`), `45b805f` (Entrega 1 rojo), `62fe858` (ajuste autorizado del CA5 de Fase 5), `93ac2ea` (`feat`) y carril rápido `608e326` (ocultar latencias en respuestas grabadas).
- **Verificación ejecutada:** `make check` en verde completo (`ruff check`/`format`, **792 passed** en pytest, `check:api` sin deriva, `tsc --noEmit`, **92 passed** en Vitest y `vite build` limpio con `responses-CYU_yztf.js` en chunk separado).

---

## Veredicto: **`APROBADO CON CONDICIONES`**

Excelente ejecución del lote: el carril rápido de `docker-compose.yml` es limpio, la disciplina TDD de `T6.9` cumple ticket a ticket sin tests relajados, los 10 criterios del addendum tienen cobertura explícita, la demo es transparente (insignia con fecha, botón «Repetir en vivo (~20 s)», latencias locales ocultas en grabaciones y cifras de la franja leídas de `/api/eval/summary` sin constantes), el checklist de `AGENTS.md §6.5` se cumple al 100 % y **no se ha tocado ninguna ruta protegida** (salvo `MEMORY.md` editado por Opus 5.5 en sus commits de estado).

Quedan **0 `P0`**, **1 `P1`** (`aplicable-directo`: carrera asíncrona en `onExample` y limpieza de cita en `preload` en `App.tsx`) y **2 `P2`** (`aplicable-directo`).

---

## Verificación TDD y cumplimiento por bloque

| Bloque / Commit | Evidencia | Valoración |
| :--- | :--- | :--- |
| **Carril rápido `ca0476d` / `79e71be`** | `docker-compose.yml`: puertos `6333`, `6334` y `6006` bindeados a `127.0.0.1`. | Cumple ✅ |
| **T6.9 Entrega 1 → Entrega 2 (`45b805f` → `62fe858` → `93ac2ea`)** | Commit en rojo previo (`45b805f`), único cambio en tests autorizado en commit propio (`62fe858`, actualiza CA5 de `App.ui.test.tsx` al nuevo comportamiento de ejemplos grabados + filtrado de `/api/query`), 0 aserciones relajadas en `93ac2ea`. | Cumple ✅ |
| **Cobertura de los 10 criterios del addendum** | C1 (`recordings.test.ts`), C2 (`queryState.test.ts`), C3 (`useFinRAGQuery.test.tsx`), C4–C6 (`App.demo.test.tsx`, `ChatPanel.test.tsx`), C7 (`queryState.test.ts`), C8 (`headline.test.ts`, `App.headline.test.tsx`), C9 (`backend/tests/demo/test_demo_files.py`), C10 (checklist §6.5 + build chunk split). | Cumple ✅ |
| **Carril rápido `608e326`** | Oculta `.latency-list` en `EvidenceInspector` cuando `hideLatency` es `true` (respuesta grabada), con test de regresión en `App.demo.test.tsx`. | Cumple ✅ |
| **Honestidad de la demo** | Insignia permanente con fecha desde `RECORDED_AT`, botón «Repetir en vivo (~20 s)» (deshabilitado en 429), textarea nunca sale de grabación, latencias ocultas en grabaciones, `selectHeadlineMetrics` devuelve `null` si falta fila servida/error (0 cifras hardcodeadas). | Cumple ✅ |
| **Checklist `AGENTS.md §6.5`** | 0 `dangerouslySetInnerHTML`/`innerHTML`; `safeExternalUrl` (`http:`/`https:`); `<main>` y skip-link intactos; `dist/assets/responses-CYU_yztf.js` (240 kB) separado del chunk inicial `index-BkEJ-EA4.js` (291 kB). | Cumple ✅ |
| **Rutas protegidas (`§3.1` / `§6.5`)** | Intactas: `contracts/`, `api/`, `docs/adr/`, `docs/api/openapi.json`, `SPEC.md`, `AGENTS.md`, `pyproject.toml`, `frontend/package*.json`, `eval/config/`. | Cumple ✅ |

---

## `P0` (Bloqueantes)

- **Ninguno.**

---

## `P1` (Alto impacto 2027)

### `P1-1` [`aplicable-directo`] — Carrera asíncrona en `onExample` y limpieza de cita en `preload` cuando `responses.json` aún está cargando
- **Ubicación:** `frontend/src/App.tsx:46-56`, `frontend/src/App.tsx:99-125`
- **Problema:**
  1. `onExample` (`App.tsx:116-125`) lanza `void getRecordedResponse(example.id).then(...)` sin token de cancelación ni guarda de desmontaje. Si el usuario pulsa un chip de ejemplo mientras el chunk lazy `responses.json` (240 kB) aún está descargando y acto seguido envía una consulta libre (`sendQuery`) o pulsa otro ejemplo, cuando la primera promesa resuelva ejecutará `showRecorded(...)` y **pisará el `loading` de la consulta en vivo** (o el segundo ejemplo).
  2. En `preload` (`App.tsx:46-56`), aunque `PRELOAD` en el reducer ignora la acción si `state.kind !== "idle"`, `setSelectedCitationId(null)` (`App.tsx:50`) se ejecuta incondicionalmente antes de `preload(...)` aunque el usuario ya haya interactuado.
- **Cambio exacto:**
  - Añadir en `App.tsx` un `const actionSeq = useRef(0)` que se incrementa en `sendQuery` y al inicio de `onExample`; dentro del `.then` de `onExample`, comprobar `if (!mounted || seq !== actionSeq.current) return` (con un `mountedRef` en `App`).
  - En el `useEffect` de precarga (`App.tsx:46-56`), no resetear `selectedCitationId` si `actionSeq.current !== 0` (solo resetear cuando aún no hubo ninguna interacción del usuario).
  - Añadir un test en `frontend/src/App.demo.test.tsx` que simule `onExample` con promesa pendiente seguido de `sendQuery` y verifique que la resolución tardía de `getRecordedResponse` no pisa el estado `loading`.

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`frontend/src/App.tsx:58-84`): `cancelPendingHeadlineLoad()` cancela el `setTimeout(0)` de la franja ejecutiva si el usuario abre la pestaña «Métricas» o lanza una consulta en el primer tick, dejando la franja permanentemente sin `Recall@5` ni `Abstention F1` incluso después de que `MetricsView` haya descargado `/api/eval/summary`. Compartir el resultado de `/api/eval/summary` desde `App` (pasando las filas a `MetricsView` cuando ya existen) evitaría tanto la doble petición como perder las cifras de la franja.
- **`P2-2` [`aplicable-directo`]** (`frontend/src/hooks/useFinRAGQuery.ts:102`): devolver `retryAt: retryAtRef.current` lee un `ref` durante el render. Mantener un `useState<number | null>(null)` en paralelo al `retryAtRef` espejo (actualizado en `FAILURE` y `reset`/`submit` expirado) evita lecturas de `ref` en fase de render (regla de React 19 `react-hooks/refs`).

---

## Preguntas de desafío para Opus 5.5

1. **Re-despliegue del Space con `T6.9`:** `T6.9` ya está fusionado en `main` (`5ff95e4`), con `responses.json` en chunk lazy y latencias ocultas en grabaciones. ¿Vas a desplegar `main` al Space de HF (`make deploy-space`) tras aplicar `P1-1` para que la demo pública refleje esta mejora de primera impresión?
2. **Frescura de `responses.json` en `main`:** `test_demo_files.py` ya garantiza que la `config` de `responses.json` coincide con `tau.json` y `groq`, pero la fecha visible en la insignia («7 dic 2026») quedará fija mientras no se regrabe. ¿Aceptamos esa fecha congelada como evidencia de la última verificación del corpus congelado, o conviene mencionar en el tooltip/README que se regraba solo si cambia el corpus o el modelo?
