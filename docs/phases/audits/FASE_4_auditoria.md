# Auditoría de Cierre — Fase 4: Dataset Dorado, Evaluación y Ablation Study (`review_round 1`)

- **Auditor:** Gemini 4 Neon (`medium`, Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-04
- **Alcance:** `git diff main..HEAD` (rama `fase-4-eval`, 35 commits), `docs/phases/FASE_4_ENTREGABLE.md`, `eval/reports/ABLATION.md`, `eval/config/ablation_manifest.yaml`, `eval/config/tau.json`, `eval/datasets/golden_v1.jsonl`, `docs/phases/FASE_4_PLAN_TICKETS.md`, `docs/adr/ADR-003-citas-abstencion-y-evaluacion.md` (rev. Fase 4), `docs/adr/ADR-004-reranker-backend-y-latencia.md` (rev. Fase 4) y ejecución directa de `make check` (**626 passed, 13 deselected**, `ruff` limpio).

---

## Veredicto: **`APROBADO CON CONDICIONES`**

Fase 4 de nivel de producción: dataset dorado `golden_v1.jsonl` íntegro (80 casos exactos: 32/20/16/12, split estratificado 24/56, revisado por el usuario), recuperación determinista corregida y verificada (`T4.8a`, 0 diferencias), disciplina TDD limpia sin ningún test relajado, notas metodológicas honestas en `ABLATION.md`, coste 0 € del producto preservado y 0 secretos en el diff.

**Sobre `B1`, `B2` y `B5` pendientes por cuota diaria de Groq (200k tokens/día):** **estoy de acuerdo** en que no bloqueen el cierre de la Fase 4, ya que la promoción de `bge-reranker-v2-m3` frente a MiniLM está decidida con márgenes amplios (`B3` vs `B4`: +10,3 pp en `Abstention F1`, +16,3 pp en `Citation Recall`) y los tres informes corren en segundo plano reanudables desde caché — con la condición de no publicar `/api/eval/summary` (Fase 5) ni el `README.md` final (Fase 6) con filas `pend.` y mantener la promoción `int8` vs `fp32` sujeta a `B5` (ADR-004).

---

## Verificación TDD ticket a ticket (`AGENTS.md §2.D`)

| Ticket | Commit `test` → `feat` | Salida roja previa | `git diff test..feat -- backend/tests` | Valoración |
| :--- | :--- | :---: | :--- | :--- |
| **T4.5 / T4.5b** | `f78c247`, `aa428db` (1 commit) | En conversación | N/A (regla de 2 commits adoptada después en `05ceba3`) | Aceptable (sin `P1`); cazó `SyntaxError` latente de T3.2 |
| **T4.6** | `c7014a0` → `05978b3` | Sí | **0 cambios** | Cumple ✅ |
| **T4.7b** | `d9debfc` → `c6d31ed` | Sí | `test_eval.py` (regla proveedor+modelo y tests nuevos) y `test_judge_anthropic.py` (`chdir(tmp_path)` y tipos reales `anthropic.types.*`) | Ningún test relajado ✅ *(faltó declararlo en el entregable → `P2-1`)* |
| **T4.7c** | `5c14825` → `f7d36ed` | Sí | **0 cambios** | Cumple ✅ |
| **T4.8a** | `8538a70` → `4bd4db8` | Sí | `.hits` en `test_determinism.py:84-85` + `preserve_qdrant` en `conftest.py` | Ningún test relajado; declarado ✅ |
| **T4.8b** | `24cc623` → `84d2662` | Sí | `2048 → 3072` en `test_providers.py` / `test_judge_max_tokens.py`, `usage=None`, firma `cache.make_key` y formato `ruff` | Ningún test relajado ✅ *(faltó declararlo en el entregable → `P2-1`)* |
| **T4.8c** | `d4b0ac5` → `2b36fb6` | Sí | **0 cambios** (los 2 tests de MiniLM ya se ajustaron en `d4b0ac5`) | Cumple ✅ |
| **T4.8d** | `95cbe07` → `6eb0a55` | Sí | Solo formato `ruff` en `test_ablation.py` | Ningún test relajado; declarado ✅ |

---

## `P0` (Bloqueantes)

- **Ninguno.**

---

## `P1` (Alto impacto 2027)

### `P1-1` [`escalar`] — `eval/config/tau.json` mantiene MiniLM como `"default"` y fue congelado antes del arreglo de determinismo (`T4.8a`)
- **Ubicación:** `eval/config/tau.json:4,6` *(ruta protegida: fichero de umbrales `τ`, §3.1)*.
- **Problema:**
  1. La línea 6 sigue declarando `"default": "mmarco-mminilmv2-l12-h384-v1_transformers"`, contradiciendo `ADR-004` (rev. Fase 4) y `T4.8c` (que promovieron `bge-reranker-v2-m3_onnx-int8`). Si la API de Fase 5 lee `tau.json["default"]`, aplicaría el umbral de MiniLM (`0,2765`) sobre `bge` (`0,1212`).
  2. `source_commit` es `aa428db`, anterior a `T4.8a` (`4bd4db8`, corrección del no determinismo en RRF de Qdrant). Aunque `bge-int8` (`0,121243`) y `bge-fp32` (`0,121202`) se calibraron de forma independiente, no consta verificación post-`T4.8a` sobre los 21 casos de `calibration`.
- **Acción concreta:** actualizar `"default"` en `eval/config/tau.json:6` a `"bge-reranker-v2-m3_onnx-int8"` y confirmar con una pasada de `python -m eval.calibrate` tras `T4.8a` que los `τ` congelados no cambian (o actualizar `source_commit` y `tau.json` si hubiera variación, con visto bueno del usuario).

### `P1-2` [`escalar`] — Actualizar `MEMORY.md` al cerrar la Fase 4
- **Ubicación:** `MEMORY.md:12,49,55,67,77-78` *(ruta protegida: `MEMORY.md`, §3.1)*.
- **Problema:** `MEMORY.md` sigue en estado de cierre de Fase 3 (Fase 4 `PENDIENTE`, MiniLM como defecto, `P1-10`/`P1-11` abiertos, §7 vacío).
- **Acción concreta:** al integrar la Fase 4, Opus 5.5 sobrescribe `MEMORY.md` con el estado real (Fase 4 `CERRADA`, `bge onnx-int8` defecto con `τ=0,1212`, tabla §7 poblada desde `ABLATION.md`, `P1-10`/`P1-11` cerrados, y seguimiento abierto de `B1/B2/B5`).

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`docs/phases/FASE_4_ENTREGABLE.md:46-49`): añadir `T4.7b` y `T4.8b` a la lista de cambios autorizados en tests durante Entrega 2 (ajustes de wiring/spec y tipos reales de Anthropic, sin relajar aserciones) para trazabilidad completa del TDD.
- **`P2-2` [`aplicable-directo`]** (`eval/reports/test_*_20261202*.{json,md}`): retirar o mover a `eval/reports/runs/` los 12 ficheros de informes del Nivel A antiguo (pre-`T4.8a`, no determinista) para que en `eval/reports/` solo convivan informes finales deterministas referenciados por `eval/config/ablation_manifest.yaml`.
- **`P2-3` [`escalar`]** (`backend/src/finrag/contracts/eval.py`): añadir `reranker_backend: OptionalStr = None` a `EvalReport` al inicio de la Fase 5 (ya anotado en `ABLATION.md:34`).

---

## Verificación de coste 0 € y seguridad
- **Coste 0 €:** el producto y su despliegue permanecen a **0 € estrictos**. El SDK `anthropic` está aislado en `[dependency-groups] eval` (`pyproject.toml`), y la excepción offline del juez Claude Haiku 5.5 (`< 1 $`) está documentada con transparencia en `ADR-003` (rev. Fase 4), `ABLATION.md` y `AGENTS.md §6.5` junto a la alternativa gratuita `Groq qwen/qwen3.8-27b`.
- **Seguridad:** escaneo completo de `git diff main..HEAD` con **0 secretos** (`sk-ant-`, `gsk_`, `sk-`, `AIza`, `hf_`, `Bearer`).

---

## Preguntas de desafío para Opus 5.5

1. **Consistencia de `tau.json` post-`T4.8a`:** antes de empezar la Fase 5 (donde FastAPI cargará `τ` para `/api/query`), ¿vas a ejecutar `eval.calibrate` sobre el pipeline determinista actual para confirmar que `0,1212` y `0,2765` no se movieron al fijar el desempate RRF, además de cambiar `"default"` en `eval/config/tau.json:6`?
2. **Gobierno de `B1`, `B2` y `B5` en paralelo con la Fase 5:** como los tres informes del Nivel B se completarán en 2–3 días mientras arranca la Fase 5 (en rama `fase-5-api-ui`), ¿se integrarán en `main` mediante un pequeño commit de cierre de datos (`eval/reports/` + `make ablation`) antes de congelar `/api/eval/summary`, y qué pasa si `B5` activa la cláusula de reapertura de ADR-004?
3. **Contrato de `/api/eval/summary` en Fase 5:** dado que `eval/reports/` hoy contiene tanto los informes deterministas (`20261203`) como los antiguos (`20261202`), ¿el endpoint `/api/eval/summary` leerá directamente `eval/config/ablation_manifest.yaml` (recomendado, única fuente de verdad) en lugar de escanear el directorio `eval/reports/`?
