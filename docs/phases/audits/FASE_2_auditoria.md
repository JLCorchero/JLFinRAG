# Auditoría de Cierre — Fase 2 (Búsqueda Híbrida Qdrant + Reranker)

- **Auditor:** Gemini 4 Neon (Staff AI Engineer / Tech Lead de banca regulada)
- **Fecha:** 2026-12-01
- **Rama auditada:** `fase-2-retrieval` (diff `main..HEAD`, 40 archivos, +5.896 / −19)
- **Objeto principal:** `docs/phases/FASE_2_ENTREGABLE.md`, `backend/src/finrag/retrieval/`, `backend/tests/retrieval/`, `backend/src/finrag/contracts/retrieval.py`, `docker-compose.yml`, `docker/ml.Dockerfile`, `pyproject.toml`, `Makefile`, `backend/README.md` y revisión de `ADR-001`.
- **Verificaciones ejecutadas:**
  - `make check` en verde (`371 passed, 6 deselected`, `ruff check` y `ruff format --check` limpios).
  - Verificación de `uv.lock`: 0 paquetes `nvidia-*`, `torch==2.15.0+cpu` y `flagembedding==1.4.2` acotados a `sys_platform == 'linux'`, `qdrant-client==1.20.0`.
  - Verificación de APIs con **Context7** (`qdrant-client` 1.20.0 / Qdrant docs y `FlagEmbedding`) e inspección directa del código fuente instalado de `qdrant_client.hybrid.fusion.reciprocal_rank_fusion`, `FlagReranker` y `BGEM3FlagModel` (en la imagen `finrag-ml:latest`).
  - Comprobación empírica de `normalize_articulo` contra los 539 pares distintos `(norma, unit_type, articulo)` de `data/processed/chunks.jsonl` (**0 discrepancias**).
  - Prueba de regresión de entorno: `RERANK_TAU=0.5 uv run pytest backend/tests/retrieval/test_pipeline.py` (**FALLA** en `test_validacion_previa_sin_llamar_al_embedder`).
  - Inspección forense de los chunks reales de `MICA:art-62` y `MICA_RTS_CASP_AUTH:art-6` en `data/processed/chunks.jsonl`.

---

## Veredicto: `APROBADO CON CONDICIONES`

La arquitectura de recuperación híbrida está bien diseñada, el contrato `RetrievalTrace` no se ha relajado, la fórmula RRF de degradación (`1 / (rrf_k + rank - 1)`) coincide exactamente con el rango 0-based de Qdrant, `normalize_articulo` valida 539/539 artículos reales del corpus, la caché ya no usa `pickle`, y la decisión D10 (contenedor `ml` Linux CPU) resuelve de forma limpia la limitación de macOS Intel sin contaminar `uv.lock` con CUDA.

No hay **`P0` bloqueantes** (se cumple el DoD de la Fase 2 y la regla acordada en T2.8 para el riesgo de latencia), **pero la fase no debe cerrarse sin resolver los 8 hallazgos `P1` `aplicable-directo` en el bucle con Hydrogen** (destacan bugs reales en `rollback()`, sanitización del slug en colecciones versionadas, cleanup de colección huérfana sin cobertura real de tests, fuga de `.env` que rompe `test_pipeline.py` en cuanto exista `RERANK_TAU`, acoplamiento de `make test-models` con `test_smoke_real.py`, y el riesgo operativo de `QDRANT_URL` en `docker-compose.yml`), ni sin que Opus 5.5 y el usuario decidan los **3 `P1` `escalar`** (latencia con el hallazgo del doble *forward* de `FlagEmbedding 1.4.2`, causa estructural de `smoke-7` en los RTS, y estrategia frente a la saturación sigmoide de `τ`).

**Resumen:** **0 `P0`** · **11 `P1`** (8 `aplicable-directo`, 3 `escalar`) · **5 `P2`** (2 `aplicable-directo`, 3 `opcional`).

---

## Valoración específica de los puntos clave desafiados

1. **Traza por rama y RRF:** La mecánica de `query_batch_points` con 3 `QueryRequest` y `SearchParams(exact=True)` es correcta, y `1.0 / (rrf_k + rank - 1)` en `_search_dense_as_hybrid` coincide con Qdrant Server y `qdrant_client.hybrid.fusion.reciprocal_rank_fusion` (confirmado vía Context7 e inspección del paquete). **Hueco detectado:** `test_qdrant_server.py` no comprueba los `rrf_score` numéricos ni que `k=60` difiera de `k=2` en el servidor (`P1-6`).
2. **Blue-green, poda y rollback por familia:** La agrupación por familia `(slug, subset)` es conceptualmente correcta, pero presenta **tres bugs concretos**: `rollback()` hace ping-pong hacia versiones *más recientes* (roll-forward) si se invoca dos veces (`P1-1`), un modelo con `_` en el nombre rompe `parse_collection_name` y crashea en `assert familia is not None` tras mover el alias (`P1-2`), y la ruta de cleanup de colección huérfana tiene 0 % de cobertura real y un riesgo de borrar la colección recién activada si `update_collection_aliases` hace timeout tras aplicarse (`P1-3`).
3. **Seguridad de la caché:** Eliminar `allow_pickle=True` y escribir con `mkstemp` + `os.replace` fue un acierto. Sin embargo, `load_embeddings` no valida dimensiones, monotonicidad de `offsets`, claves faltantes ni finitud, e `indexer.py` silencia cualquier `ValueError` de caché corrupta/manipulada sin aviso (`P1-7`).
4. **Determinismo y reproducibilidad:** Sólidos en fp32 y `exact=True`. Dos fugas: los tests no aíslan `.env` (`P1-4`, ya falla con `RERANK_TAU=0.5`), y `BgeM3Embedder.precision` declararía `"fp16"` en CPU aunque `FlagEmbedding 1.4.2` fuerza `fp32` en CPU (`P2-2`).
5. **Separación de tests de modelos y tests por defecto:** `make check` está bien aislado en Mac, pero `make test-models` (`-m "models"`) arrastra `test_smoke_real.py` (`models` + `corpus`), que carece de `skip` si falta `chunks.jsonl` y además sigue hardcodeado a `max_length=512` frente a D7 (`640`) (`P1-5`).
6. **Riesgo de leakage del humo frente al dataset dorado:** La rotación a artículos secundarios y el congelamiento previo son correctos, pero cruzar solo `expected_article_ids` en Fase 4 dejaría pasar un leakage semántico de `smoke-7` si la misma pregunta se reetiquetara con `MICA:art-62` (`P1-10`). Además, `rerank_max_length=640` debería validarse contra el máximo de tokens de los 1.523 chunks del corpus, no solo sobre los 160 pares del humo.
7. **Análisis de `smoke-7`:** El diagnóstico del entregable ("ambigüedad legítima, no un fallo de retrieval") es **incompleto**. Inspeccionando `chunks.jsonl`, `MICA_RTS_CASP_AUTH:art-6` tiene cabecera `RTS MiCA 2025/305 · Art. 6 · ...` y **no contiene en todo el texto ni "autorización" ni "proveedor de servicios de criptoactivos"** (términos del título del RTS que sí aparecen 3 veces en la cabecera de `MiCA art. 62`). Además el top-1 fue `MiCA art. 62.3` (antecedentes penales, no blanqueo) y no se comprobó si el RTS entró siquiera en el top-20 (`P1-10`).
8. **Puntuaciones del reranker comprimidas cerca de 1:** Ver `0.973–0.994` en `smoke-7` (consulta *in-corpus*) no prueba que todo puntúe cerca de 1; refleja saturación normal de la sigmoide $\sigma(z)$ para logits positivos altos ($z \approx 3{,}6\text{–}5{,}1$). **Alerta:** la idea del entregable de usar el margen $s_1 - s_k$ para abstener produciría falsos negativos masivos en artículos largos sub-chunkeados; la vía sólida es calibrar temperatura $\sigma(z/T)$ en `calibration` (`P1-11`).
9. **Riesgo de latencia (~57 s p50 con 2 hilos):** **No debe bloquear la Fase 2** (se cumplió T2.8, Haswell 2013 sin AVX-512/VNNI no representa HF Spaces, y bajar candidatos o cambiar modelo sin el dataset dorado sería optimizar a ciegas), **pero SÍ debe ser puerta obligatoria antes de congelar métricas y calibrar `τ` en la Fase 4** (y la opción `(d)` de aceptar ~57 s debe descartarse). **Hallazgo crítico inédito:** inspeccionando `FlagEmbedding 1.4.2`, tanto `FlagReranker.compute_score_single_gpu` como `BGEM3FlagModel.encode_single_device` ejecutan un *probe* OOM con un **forward pass completo del primer batch (los 8 pares más largos) en cada consulta y descartan el resultado**, inflando gratis la latencia del reranker un ~35–45 % y doblando `embed_ms` (`P1-9`).
10. **`QDRANT_URL` fijo en `docker-compose.yml`:** **Merece arreglo (`P1-8`)**. El estado actual introduce un fallo silencioso peligroso: si el usuario configura `QDRANT_URL` y `QDRANT_API_KEY` de Cloud en `.env` (paso 1 del README) y lanza `make index` sin `-e`, indexará en local y enviará la API key de Cloud por HTTP a `http://qdrant:6333`.

---

## `P0` — Bloqueantes

Ninguno.

---

## `P1` — Alto impacto (producción 2027)

### `P1-1` — `rollback()` hace *roll-forward* (ping-pong a la versión rota) en lugar de retroceder cronológicamente
- **Ubicación:** `backend/src/finrag/retrieval/indexer.py:139-158` y `backend/src/finrag/retrieval/indexer.py:309-336`
- **Etiqueta:** `aplicable-directo`
- **Problema:** `_inactive_family_sorted()` devuelve todas las colecciones inactivas de la familia ordenadas de más reciente a más antigua sin filtrar `ts < active_ts`. Si existen `C1 < C2 < C3` (`keep_previous=2`) y se hace `rollback` de `C3 → C2`, un segundo `rollback` elige `C3` (la versión rota de la que se acaba de salir) en vez de `C1`. Con `keep_previous=1`, invocar `rollback` dos veces por error revierte silenciosamente a la colección rota en lugar de lanzar `RuntimeError("no hay colección anterior a la que volver")`.
- **Corrección concreta:**
  1. En `rollback()`, extraer el timestamp `active_ts` de `parse_collection_name(activa)` y filtrar las candidatas de `_inactive_family_sorted` a aquellas con `ts < active_ts` (estrictamente anteriores a la activa).
  2. Si no queda ninguna colección con `ts < active_ts`, lanzar `RuntimeError("no hay colección anterior a la que volver")`.
  3. Añadir en `backend/tests/retrieval/test_indexer.py`: (a) dos rollbacks seguidos con `keep_previous=1` → el segundo lanza `RuntimeError`; (b) con `keep_previous=2` y tres colecciones `C1 < C2 < C3`, primer rollback va a `C2`, segundo rollback va a `C1`, tercero lanza `RuntimeError`.

### `P1-2` — Slug de modelo con guiones bajos (`_`) rompe el parseo de colecciones y crashea tras mover el alias
- **Ubicación:** `backend/src/finrag/retrieval/indexer.py:30-34`, `backend/src/finrag/retrieval/indexer.py:78-81` y `backend/src/finrag/retrieval/indexer.py:292-293`
- **Etiqueta:** `aplicable-directo`
- **Problema:** `_COLLECTION_NAME_RE` restringe `slug` a `[a-z0-9.-]+` (sin `_`), pero `collection_prefix()` no sanitiza el nombre del modelo (`embedding_model.rstrip("/").split("/")[-1].lower()`). Cualquier modelo de Hugging Face con guion bajo (p. ej. `intfloat/multilingual_e5_large`) crea la colección, sube todos los puntos y mueve el alias, y **crashea en línea 293 en `assert familia is not None`** (y además `assert` desaparece con `python -O`), dejando rota permanentemente la poda, la reutilización y el rollback.
- **Corrección concreta:**
  1. En `collection_prefix()`, sanitizar el slug sustituyendo cualquier secuencia fuera de `[a-z0-9.-]` (incluidos `_` y espacios) por `-`, recortando `-` iniciales/finales (`re.sub(r"[^a-z0-9.-]+", "-", raw_slug).strip("-")`), y lanzar `ValueError` si el slug resultante queda vacío.
  2. Sustituir `assert familia is not None` en línea 293 por una comprobación explícita que lance `RuntimeError`.
  3. Añadir tests en `backend/tests/retrieval/test_indexer.py` con un embedder de nombre `"org/modelo_con_guion_bajo"` verificando `build_index` + poda + `rollback`.

### `P1-3` — Ruta crítica de cleanup *blue-green* sin cobertura real de tests y riesgo al borrar tras fallo de alias
- **Ubicación:** `backend/src/finrag/retrieval/indexer.py:242-289` y `backend/tests/retrieval/test_indexer.py:231-253`
- **Etiqueta:** `aplicable-directo`
- **Problema:**
  1. `test_conteo_erroneo_alias_intacto_y_sin_huerfana` usa `_DropEmbedder`, que falla en `indexer.py:228-229` **antes** de crear la colección. Ningún test ejecuta nunca `indexer.py:266-269` (conteo distinto en Qdrant) ni `indexer.py:286-289` (`delete_collection` en el `except BaseException`).
  2. Si `client.upsert` o `client.count` falla por un error de red, `client.delete_collection(collection)` dentro del `except` puede lanzar otra excepción que **enmascara el error original**.
  3. Si `client.update_collection_aliases` hace timeout en el cliente después de que Qdrant Server sí haya conmutado el alias, `client.delete_collection(collection)` en el `except` **borraría la colección a la que ahora apunta el alias activo**.
- **Corrección concreta:**
  1. Separar el `try/except` de creación/carga/conteo (líneas 242–270) del cambio de alias (líneas 272–285): si falla durante carga/conteo, intentar `client.delete_collection(collection)` dentro de un `try/except Exception` que registre un `logging.warning` sin ocultar la excepción original. Si falla durante `update_collection_aliases`, comprobar primero con `_alias_collection(client, alias)` si el alias ya apunta a `collection` antes de borrarla (y si la consulta de estado también falla, no borrar a ciegas y propagar la excepción).
  2. Añadir tests en `backend/tests/retrieval/test_indexer.py` que ejerciten realmente las líneas 266–289: (a) un cliente envuelto cuyo `count()` devuelve un número erróneo tras el `upsert` → lanza `RuntimeError`, el alias sigue en la colección previa y la colección nueva se ha borrado; (b) un cliente cuyo `upsert()` lanza `RuntimeError` → alias intacto y sin colección huérfana; (c) si `delete_collection` falla durante el cleanup, se propaga la excepción original del `upsert`.

### `P1-4` — Fuga de `.env` y variables de entorno en la suite de tests de `retrieval` (rompe con `RERANK_TAU`)
- **Ubicación:** `backend/tests/retrieval/test_pipeline.py:129-134, 291`, `backend/tests/retrieval/test_search.py:100-105`, `backend/tests/retrieval/test_qdrant_server.py:106-111`, `backend/tests/retrieval/test_smoke_real.py:39-44`
- **Etiqueta:** `aplicable-directo`
- **Problema:** Al instanciar `RetrievalSettings(...)` sin `_env_file=None` ni limpieza de entorno, los tests heredan `RERANK_TAU` (y otros ajustes) del entorno o de `.env`. Reproducido durante esta auditoría: `RERANK_TAU=0.5 uv run pytest backend/tests/retrieval/test_pipeline.py` **falla** en `test_validacion_previa_sin_llamar_al_embedder` (línea 173). En cuanto se fije `RERANK_TAU` en `.env` en la Fase 4, `make check` se romperá en local.
- **Corrección concreta:**
  1. Pasar `_env_file=None` en todas las instanciaciones de `RetrievalSettings` en `test_pipeline.py`, `test_search.py`, `test_qdrant_server.py` y `test_smoke_real.py`, y pasar `rerank_tau=None` explícitamente donde se asume ausencia de `tau` (o crear un `conftest.py` en `backend/tests/retrieval/` con un fixture `autouse` que limpie las variables de `RetrievalSettings` igual que `test_filters.py`, exceptuando las pruebas que necesiten `QDRANT_URL` si aplica).
  2. Verificar que `RERANK_TAU=0.5 make check` pasa en verde al 100 %.

### `P1-5` — `make test-models` arrastra el humo de corpus completo y `test_smoke_real.py` sigue en `max_length=512`
- **Ubicación:** `Makefile:38-39`, `backend/tests/retrieval/test_smoke_real.py:30-38`, `backend/README.md:136-137`
- **Etiqueta:** `aplicable-directo`
- **Problema:**
  1. `make test-models` ejecuta `-m "models"`, que selecciona también `test_smoke_real.py` (`@pytest.mark.models` + `@pytest.mark.corpus`). Si no existe `data/processed/chunks.jsonl`, falla con `FileNotFoundError` (a diferencia de `test_integrity.py`, que hace `pytest.skip`), y si existe sin caché de embeddings, lanza 43 min de indexación. Contradice `backend/README.md:136` (que solo exige `make ml-build`).
  2. En `test_smoke_real.py:30`, `BgeReranker` sigue hardcodeado con `max_length=512`, desalineado con la decisión D7 vigente (`640` en `RetrievalSettings`, `BgeReranker` y `bench`).
- **Corrección concreta:**
  1. Cambiar `Makefile:39` a `docker compose run --rm ml uv run pytest -m "models and not corpus" -o addopts="-q --strict-markers"` (y opcionalmente añadir un target `test-smoke` para `test_smoke_real.py` en `Makefile` y `.PHONY`, alineado con `backend/README.md`).
  2. En `test_smoke_real.py`, comprobar `if not _CHUNKS_PATH.exists(): pytest.skip("chunks.jsonl no existe; ejecuta make ingest")` dentro del fixture `smoke_retriever`, y actualizar línea 30 a `max_length=640` (o usar `settings.rerank_max_length`).

### `P1-6` — `test_qdrant_server.py` no demuestra que Qdrant Server respete `Rrf(k=60)` frente a `k=2`
- **Ubicación:** `backend/tests/retrieval/test_qdrant_server.py:114-145`
- **Etiqueta:** `aplicable-directo`
- **Problema:** El propósito explícito del test contra el servidor Docker (plan T2.8) es garantizar que el servidor Qdrant no ignora `Rrf(k=60)` (ya que el valor por defecto es `k=2`). Sin embargo, líneas 142–144 solo comparan la lista de `chunk_id` sobre 4 puntos arbitrarios, sin comparar los `rrf_score` ni comprobar que `k=60` y `k=2` difieren. Si un servidor Qdrant ignorara `k=60`, los `rrf_score` serían ~30× mayores (`~0,5–1,0` frente a `~0,0167–0,0333`), pero el test actual pasaría en falso.
- **Corrección concreta:**
  1. En `test_qdrant_server.py`, comprobar también que los `rrf_score` devueltos por `HybridSearcher` coinciden numéricamente con `referencia` (`pytest.approx(p.score, rel=1e-5)`), lo que distingue inequívocamente `k=60` (`<= 2/60`) de `k=2` (`>= 1/2`).
  2. Opcionalmente, añadir una aserción con `rrf_k=2` vs `rrf_k=60` verificando puntuaciones/orden distintos en el servidor real.

### `P1-7` — Validación incompleta de integridad en `load_embeddings` y silenciamiento de corrupción de caché
- **Ubicación:** `backend/src/finrag/retrieval/embedding_cache.py:36-109` y `backend/src/finrag/retrieval/indexer.py:169, 219-229`
- **Etiqueta:** `aplicable-directo`
- **Problema:**
  1. `load_embeddings()` solo valida `chunk_ids` con `allow_pickle=False`. No verifica la presencia de todas las claves esperadas (`KeyError`), ficheros truncados (`zipfile.BadZipFile`/`EOFError`), `dense.ndim == 2`, `dense.shape[0] == len(expected_chunk_ids)`, `len(offsets) == len(expected_chunk_ids) + 1`, monotonicidad y límites de `offsets` (`0 == offsets[0] <= ... <= offsets[-1] == len(indices) == len(values)`), ni finitud (`np.isfinite`) ni `values > 0`. Si `dense` tuviera menos filas que `chunk_ids`, `load_embeddings` devolvería silenciosamente una lista truncada sin lanzar `ValueError`.
  2. `indexer.py:222` captura `ValueError` junto con `FileNotFoundError` sin emitir ningún log de aviso; una caché manipulada (p. ej. con un array `object`/pickle) o corrupta pasaría desapercibida.
  3. `build_index(..., keep_previous=-1)` no valida `keep_previous >= 0`: en línea 294 `lista[-1:]` borraría solo la última colección y conservaría el resto.
- **Corrección concreta:**
  1. En `load_embeddings()`, envolver la apertura/lectura de claves para convertir `KeyError`, `OSError`, `EOFError` y `zipfile.BadZipFile` en `ValueError` claro en español; validar formas (`dense.ndim == 2`, filas == `len(expected_chunk_ids)`), `offsets` (longitud `N+1`, inicio `0`, monótono no decreciente, fin igual a `len(indices) == len(values)`), `np.all(np.isfinite(dense))`, `np.all(np.isfinite(values))` y `np.all(values > 0)`.
  2. En `build_index()`, validar `if keep_previous < 0: raise ValueError("keep_previous debe ser >= 0")` al inicio (fail-fast) y separar `except FileNotFoundError:` de `except ValueError as exc:` emitiendo `logger.warning("Caché de embeddings inválida (%s): %s; se recalculará", cache_path, exc)`.
  3. Añadir tests unitarios en `test_embedding_cache.py` (caché con `dense` truncado, `offsets` inválido, `NaN`, fichero corrupto y `.npz` con array `object`/pickle rechazado con `ValueError`) y en `test_indexer.py` (`keep_previous=-1` → `ValueError`).

### `P1-8` — `QDRANT_URL` fijo en `docker-compose.yml` crea un riesgo silencioso al apuntar a Qdrant Cloud
- **Ubicación:** `docker-compose.yml:21-30`, `.env.example:10`, `backend/src/finrag/retrieval/config.py:21, 39-45`, `Makefile:35-36`, `backend/README.md:116-129`
- **Etiqueta:** `aplicable-directo`
- **Problema:** `docker-compose.yml:23` fija `QDRANT_URL: http://qdrant:6333`, prevaleciendo sobre `.env`. Si el usuario sigue el paso 1 del README (poner `QDRANT_URL` y `QDRANT_API_KEY` de Cloud en `.env`) y ejecuta `make index` olvidando `-e`, indexará silenciosamente en el Qdrant local y enviará la `QDRANT_API_KEY` de Cloud en texto plano por HTTP al contenedor `qdrant`. Además, `depends_on: - qdrant` levanta innecesariamente un Qdrant local cuando se apunta a Cloud.
- **Corrección concreta:**
  1. En `docker-compose.yml:23`, cambiar a `QDRANT_URL: ${QDRANT_URL:-http://qdrant:6333}`.
  2. En `.env.example:10`, dejar comentada `# QDRANT_URL=http://localhost:6333` (documentando que sin definir usa `localhost:6333` en el host y `http://qdrant:6333` dentro del contenedor `ml`, y que para Qdrant Cloud basta descomentarla con `https://<cluster>:6333`).
  3. En `backend/src/finrag/retrieval/config.py`, añadir un validador `mode="before"` en `qdrant_url` para que una cadena vacía `""` caiga al valor por defecto `"http://localhost:6333"` (consistente con `qdrant_api_key` y `rerank_tau`), y añadir test en `test_filters.py`.
  4. En `Makefile`, añadir `index-cloud` con `docker compose run --rm --no-deps ml uv run python -m finrag.retrieval index` (evita levantar `qdrant` local), y actualizar `backend/README.md:116-129` eliminando la necesidad de `-e` y avisando de comentar `QDRANT_URL=http://localhost:6333` en `.env` locales previos.

### `P1-9` — Latencia del reranker (~57 s p50) y doble *forward pass* oculto en `FlagEmbedding 1.4.2`
- **Ubicación:** `backend/src/finrag/retrieval/reranker.py:53-76`, `backend/src/finrag/retrieval/embedder.py:89-126`, `docs/phases/FASE_2_ENTREGABLE.md:49-68, 132-137`, `docs/adr/ADR-001-stack-rag-coste-cero.md:119-121`
- **Etiqueta:** `escalar`
- **Problema:**
  1. La latencia medida con 2 hilos (57,2 s p50 / 64,5 s p95) supera 16× la regla de 4 s y 8× el presupuesto total de 8 s. Aunque no debe bloquear la Fase 2 (se cumplió T2.8 y Haswell 2013 no representa HF Spaces), **sí bloquea operativamente la Fase 4 y la Fase 5**: evaluar 80 consultas × variantes de ablation tardaría horas, cambiar/cuantizar el reranker *después* de calibrar `τ` invalidaría `τ` y el ablation, y la opción `(d)` del entregable ("aceptar ~57 s como limitación documentada") es inviable para `POST /api/query` síncrono (timeouts de proxy/navegador).
  2. **Hallazgo crítico de inspección en `finrag-ml:latest` (`FlagEmbedding 1.4.2`):** tanto `FlagReranker.compute_score_single_gpu` como `BGEM3FlagModel.encode_single_device` ejecutan en **cada llamada** un bucle `while flag is False` que corre un **forward pass completo del primer batch (los 8 pares más largos de los 20 en el reranker, y la consulta entera en `encode_query`) y descarta su salida**, para volver a ejecutarlo inmediatamente después en el bucle de inferencia. Esto desperdicia ~35–45 % del tiempo total del reranker (~18–25 s en la máquina actual) y dobla `embed_ms` (~245 ms → 491 ms), además de poder entrar en bucle si ocurre un `RuntimeError` no-OOM en CPU.
- **Corrección concreta:**
  1. Abrir un ADR específico al inicio de la Fase 3 (y **antes de congelar el ablation y calibrar `τ` en la Fase 4**) que: (a) mida una baseline real en CPU moderna equivalente a HF Spaces (un Space temporal gratuito o runner Linux moderno); (b) elimine el wrapper `FlagReranker` en favor de inferencia directa con `AutoModelForSequenceClassification` u `onnxruntime` INT8 (ganando el ~35–45 % del doble forward desde el día 1 + 2–4× por INT8 en Xeon con VNNI); y (c) fije un techo pragmático de latencia descartando la opción `(d)` de ~60 s.

### `P1-10` — Diagnóstico incompleto de `smoke-7` (desventaja estructural de los RTS en `embedding_text`) y hueco anti-leakage
- **Ubicación:** `docs/phases/FASE_2_ENTREGABLE.md:122-127`, `backend/tests/retrieval/smoke_queries.yaml:23-25`, `docs/phases/FASE_2_PLAN_TICKETS.md:294-296`
- **Etiqueta:** `escalar`
- **Problema:**
  1. El entregable atribuye el fallo de `smoke-7` únicamente a "ambigüedad legítima entre norma y RTS, no un fallo de retrieval", sin siquiera comprobar si `MICA_RTS_CASP_AUTH:art-6` apareció en el top-20 de etapa 1. Al inspeccionar los chunks reales, `32025R0305:art-6:0` tiene cabecera `RTS MiCA 2025/305 · Art. 6 · Detección y prevención del blanqueo...` y **nunca menciona "autorización" ni "proveedor de servicios de criptoactivos"** (porque están en el título del RTS y se remiten mediante *"A efectos del artículo 62, apartado 2, letra i), del Reglamento (UE) 2023/1114"*), mientras que `MiCA art. 62` repite ambos términos 3 veces en su cabecera. Es una **debilidad estructural real de `embedding_text` para todos los RTS (Nivel 2 UE)**, agravada porque el top-1 de `smoke-7` fue `MiCA art. 62.3` (antecedentes penales), no `art. 62.2.i` (blanqueo).
  2. Si el script anti-leakage de la Fase 4 solo cruza `expected_article_ids`, una consulta sobre blanqueo en solicitudes CASP etiquetada con `MICA:art-62` pasaría el filtro pese a ser semánticamente `smoke-7` (ya inspeccionada).
- **Corrección concreta:**
  1. Verificar con la traza completa (20 candidatos) si `MICA_RTS_CASP_AUTH:art-6` falla en Recall@20 (etapa 1) o en reranking (etapa 2).
  2. Decidir si en la Fase 4 se mantiene `embedding_text` intacto como baseline o se prueba una variante (con ADR y cambio controlado en `contracts/legal.py`) que anteponga el ámbito descriptivo corto del reglamento en los RTS.
  3. En la Fase 4, ampliar el control anti-leakage para comprobar no solo `expected_article_ids` sino también similitud léxica/semántica frente a las 8 consultas de `smoke_queries.yaml` (y excluir las preguntas sobre el par `MICA:art-62` + blanqueo de `smoke-7`).

### `P1-11` — Riesgo de mal diseño en la calibración de `τ` ante la saturación sigmoide del reranker
- **Ubicación:** `docs/phases/FASE_2_ENTREGABLE.md:128-130`, `backend/src/finrag/retrieval/reranker.py:76`
- **Etiqueta:** `escalar`
- **Problema:** El entregable observa puntuaciones `0,973–0,994` en `smoke-7` (consulta *in-corpus* con varios artículos relevantes) y propone valorar el margen `s1 - sk` como señal adicional para `τ`. Usar el margen `s1 - sk` para abstener es **contraproducente en RAG legal con sub-chunking**: cuando una consulta legítima apunta a un artículo largo dividido en 4–6 sub-chunks (como MiCA art. 62 o DORA art. 19), los top-5 son todos altamente relevantes y el margen `s1 - s5` es mínimo, provocando abstenciones erróneas en preguntas válidas. Por otro lado, la sigmoide pura $\sigma(z)$ sí comprime la zona alta ($z \in [3, 8] \to [0{,}95, 0{,}9997]$), reduciendo resolución si los *hard negatives* bancarios caen en $z \in [0, 3]$.
- **Corrección concreta:**
  1. Descartar el margen `s1 - sk` como señal de abstención.
  2. En la Fase 4 (solo sobre el split `calibration`), analizar la distribución de **logits crudos** $z$ entre positivos y negativos/*hard negatives* bancarios; si la zona de separación queda comprimida cerca de 1, aplicar *temperature scaling* $\sigma(z / T)$ (con $T > 1$ calibrado solo en `calibration`), que mantiene intacto el rango `[0, 1]` del contrato `RetrievalTrace` y mejora la estabilidad de `τ` y la legibilidad en el Inspector de Evidencia.

---

## `P2` — Polish, DX y documentación

### `P2-1` — Validación de `--threads` y `choices` de `--norma` en la CLI
- **Ubicación:** `backend/src/finrag/retrieval/__main__.py:156-159, 269`
- **Etiqueta:** `aplicable-directo`
- **Problema:** `--threads 0` o negativo delega un error crudo de PyTorch, y `--norma` no declara `choices=[n.value for n in Norma]`, perdiendo validación y ayuda automática en `argparse`.
- **Corrección concreta:** Validar `if args.threads < 1: raise ValueError("--threads debe ser >= 1")` en `_run_bench`, añadir `choices=[n.value for n in Norma]` en `p_search.add_argument("--norma", ...)` y cubrir ambos casos en `test_bench.py` / `test_pipeline.py`.

### `P2-2` — Inconsistencia de `precision` en CPU con `use_fp16=True` y validación de dimensión/finitud en `BgeM3Embedder`
- **Ubicación:** `backend/src/finrag/retrieval/embedder.py:79-82, 129-151`
- **Etiqueta:** `aplicable-directo`
- **Problema:** `FlagEmbedding 1.4.2` fuerza `self.model.float()` (fp32) cuando `device == "cpu"`, pero `BgeM3Embedder.precision` devolvería `"fp16"` si `use_fp16=True`, generando una segunda caché `.npz` bajo clave `"fp16"` con vectores realmente `fp32`. Además, `_to_embedded_texts` no verifica `len(fila_densa) == self.dim` ni `math.isfinite` (a diferencia de `BgeReranker`).
- **Corrección concreta:** En `BgeM3Embedder.precision`, si `self.device == "cpu"` (o al resolver a `"cpu"`), devolver `"fp32"` (o lanzar `ValueError` si `device == "cpu"` y `use_fp16=True`), y comprobar `len(fila_densa) == self.dim` y `math.isfinite` en `_to_embedded_texts`, con test unitario con doble/stub en `test_embedder.py`.

### `P2-3` — Inconsistencias menores en `docs/phases/FASE_2_ENTREGABLE.md`
- **Ubicación:** `docs/phases/FASE_2_ENTREGABLE.md:8, 45, 85, 91-97`
- **Etiqueta:** `opcional`
- **Problema:** El entregable conserva rastros anteriores a T2.9 y al cierre de D7: línea 8 indica "pendiente de T2.9 (docs)" (ya integrado), línea 45 dice "análisis pendiente de confirmar con la traza" contradiciendo §6 línea 122 ("Confirmado con la traza"), línea 85 dice "`max_length` provisional 512" en D7 (ya decidido en 640 en §1), y §3 omite `backend/README.md` de los archivos modificados.
- **Corrección concreta:** Actualizar esas 4 líneas al consolidar el entregable final tras el bucle de auditoría (lo aplica Opus 5.5).

### `P2-4` — Capa cacheable de `docker/ml.Dockerfile`, usuario no-root y fijación de `revision` en HF Hub
- **Ubicación:** `docker/ml.Dockerfile:15-18`, `backend/src/finrag/retrieval/embedder.py:89`, `backend/src/finrag/retrieval/reranker.py:53`
- **Etiqueta:** `opcional`
- **Problema:** `COPY backend/ backend/` antes de `uv sync` invalida la capa de instalación del entorno virtual ante cualquier cambio de código Python; el contenedor corre como `root` (HF Spaces usa usuario no-root UID 1000); y los modelos HF no fijan `revision` (commit SHA) para reproducibilidad estricta ante actualizaciones silenciosas del repo remoto.
- **Corrección concreta:** Usar el patrón estándar de `uv` en dos pasos (`--no-install-project` solo con `pyproject.toml`/`uv.lock`, y después `COPY backend/` + `uv sync --frozen --all-groups`), valorar `USER 1000` al preparar el Dockerfile de despliegue (Fase 5/6) y valorar `embedding_revision` / `reranker_revision` opcionales en `RetrievalSettings`.

### `P2-5` — Doble lectura de `chunks.jsonl`, detección temprana de `chunk_id` duplicados y clave de reutilización
- **Ubicación:** `backend/src/finrag/retrieval/indexer.py:53-75, 183-196`
- **Etiqueta:** `opcional`
- **Problema:** `build_index` lee `chunks_path` dos veces (`load_indexable_chunks` y `read_bytes()`); no comprueba `chunk_id` duplicados antes de embeber 43 min (solo fallaría al final en el conteo de Qdrant); y la condición de reutilización (`_collection_prefix_of(activa) == prefix`) no incluye `precision` ni `doc_max_length` (a diferencia de `corpus_embedding_key`), aunque hoy ambos son constantes en producción.
- **Corrección concreta:** Calcular el `sha256` en una sola lectura, validar `len(set(chunk_ids)) == len(chunk_ids)` antes de cargar/calcular embeddings, y documentar la invariante de `precision`/`doc_max_length` (o incluir un hash corto de configuración si alguna vez se experimenta con varios valores).

---

## Preguntas de desafío para Opus 5.5

1. **Secuenciación del ADR de latencia frente a la Fase 4 (con el doble *forward* de `FlagEmbedding`):** Sabiendo que `FlagReranker` ejecuta dos veces el batch más largo por consulta (~35–45 % de tiempo desperdiciado) y que cambiar de backend/cuantización/modelo tras calibrar `τ` invalidaría toda la Fase 4, ¿vais a cerrar el ADR del reranker (sustituyendo `FlagReranker` por `transformers` directo u ONNX INT8 y midiendo en hardware equivalente a HF Spaces) **antes** de ejecutar el Ablation Study y calibrar `τ` en la Fase 4?
2. **Calibración de `τ` bajo saturación sigmoide sin romper el contrato `[0, 1]`:** Descartado el margen `s1 - sk` (dañino para artículos largos con varios sub-chunks relevantes), si en el split `calibration` los *hard negatives* bancarios comprimen la frontera de decisión por encima de `0,90`, ¿preferís calibrar `τ` directamente sobre la sigmoide cruda o introducir *temperature scaling* $\sigma(z/T)$ (ajustado solo en `calibration`), manteniendo intacto el contrato `rerank_score ∈ [0, 1]` y mejorando la legibilidad en el Inspector de Evidencia?
3. **Desventaja estructural de los 4 RTS en `embedding_text` (`smoke-7`):** Dado que `RTS MiCA 2025/305 · Art. 6` carece de "autorización" y "proveedor de servicios de criptoactivos" porque el ámbito del reglamento no se incluye en `embedding_text`, ¿aceptáis esta limitación como baseline en el ablation de Fase 4 o incluiréis como hipótesis controlada añadir un subtítulo/ámbito del acto en `embedding_text` (requiriendo ADR y cambio en `contracts/legal.py`)?

---

## Para Hydrogen

Aplica **únicamente** los hallazgos `aplicable-directo` listados abajo, en este orden. **No toques ninguna ruta protegida** (`AGENTS.md` §3.1: `backend/src/finrag/contracts/`, `docs/adr/`, `docs/corpus/`, `pyproject.toml`, `uv.lock`, `AGENTS.md`, `MEMORY.md`, `eval/datasets/`). No hagas commits.

1. **`P1-1` (`indexer.py` + `test_indexer.py`) — `rollback()` estrictamente cronológico:**
   - Filtrar las candidatas de `rollback()` a colecciones inactivas de la misma familia con `ts < active_ts`.
   - **Aceptación:** test con `keep_previous=1` (2.º rollback lanza `RuntimeError`) y test con `keep_previous=2` sobre `C1 < C2 < C3` (`C3 → C2 → C1 → RuntimeError`).
2. **`P1-2` (`indexer.py` + `test_indexer.py`) — Sanitización de `slug` y eliminación de `assert`:**
   - Sanitizar `slug` en `collection_prefix()` a `[a-z0-9.-]+` (sustituyendo `_` y otros caracteres por `-`, error si queda vacío) y reemplazar `assert familia is not None` por `RuntimeError`.
   - **Aceptación:** test de `build_index` + poda + `rollback` con un modelo cuyo nombre contiene `_` (p. ej. `"org/modelo_con_guion_bajo"`).
3. **`P1-3` (`indexer.py` + `test_indexer.py`) — Cleanup seguro en *blue-green* y cobertura real:**
   - Separar el cleanup de carga/conteo del cambio de alias, no enmascarar la excepción original si falla `delete_collection`, y no borrar la colección nueva si el alias ya apunta a ella tras un fallo/timeout de `update_collection_aliases`.
   - **Aceptación:** tests nuevos que provocan (a) conteo erróneo real en Qdrant tras `upsert`, (b) excepción dentro de `upsert`, y (c) fallo de `delete_collection` en cleanup sin ocultar el error original; en todos los casos el alias queda intacto y sin huérfana cuando procede.
4. **`P1-7` (`embedding_cache.py`, `indexer.py`, `test_embedding_cache.py`, `test_indexer.py`) — Validación completa de caché y `keep_previous >= 0`:**
   - Validar claves, corrupción zip, `dense.ndim == 2`, `dense.shape[0] == N`, `offsets` (longitud `N+1`, inicio `0`, monótono, fin igual a `len(indices) == len(values)`), finitud y `values > 0` en `load_embeddings()`; validar `keep_previous >= 0` en `build_index()`; emitir `logger.warning` en `indexer.py` cuando `load_embeddings` lanza `ValueError`.
   - **Aceptación:** tests para caché truncada, `offsets` roto, `NaN`, fichero `.npz` corrupto/con array `object` (pickle), y `keep_previous=-1`.
5. **`P1-4` (`test_pipeline.py`, `test_search.py`, `test_qdrant_server.py`, `test_smoke_real.py`) — Aislamiento de `.env` y entorno en tests:**
   - Usar `_env_file=None` (y limpieza de variables de `RetrievalSettings` o `rerank_tau=None` explícito) en toda la suite de `retrieval/`.
   - **Aceptación:** `RERANK_TAU=0.5 make check` termina en verde sin fallos.
6. **`P1-5` (`Makefile`, `test_smoke_real.py`, `backend/README.md`) — Separación de `make test-models` y alineación a `max_length=640`:**
   - Cambiar `test-models` en `Makefile` a `-m "models and not corpus"`, añadir `pytest.skip` en `test_smoke_real.py` si falta `data/processed/chunks.jsonl`, y actualizar `max_length=640` en `test_smoke_real.py:30`.
   - **Aceptación:** `uv run pytest --collect-only -q -o addopts="" -m "models and not corpus"` selecciona solo `test_embedder.py` y `test_reranker.py` (2 tests); `test_smoke_real.py` usa `max_length=640` y hace `skip` limpio si falta `chunks.jsonl`.
7. **`P1-6` (`test_qdrant_server.py`) — Verificación real de `Rrf(k=60)` contra Qdrant Server:**
   - Verificar también `rrf_score` frente a `reciprocal_rank_fusion(..., ranking_constant_k=60)` (y opcionalmente contraste `k=60` vs `k=2`).
   - **Aceptación:** si Qdrant local está levantado, `uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"` pasa en verde comprobando los scores RRF de `k=60`.
8. **`P1-8` (`docker-compose.yml`, `.env.example`, `config.py`, `Makefile`, `backend/README.md`, `test_filters.py`) — `QDRANT_URL` sin anulación silenciosa de `.env`:**
   - Usar `QDRANT_URL: ${QDRANT_URL:-http://qdrant:6333}` en `docker-compose.yml`, comentar `# QDRANT_URL=http://localhost:6333` en `.env.example`, tratar `QDRANT_URL=""` como default `"http://localhost:6333"` en `RetrievalSettings`, añadir `index-cloud` (`--no-deps`) en `Makefile` y actualizar `backend/README.md`.
   - **Aceptación:** `QDRANT_URL=""` produce `"http://localhost:6333"` en `test_filters.py`; `docker compose config` resuelve `http://qdrant:6333` por defecto y respeta `QDRANT_URL=https://ejemplo:6333` del entorno sin `-e`.
9. **`P2-1` (`__main__.py` + tests) — CLI `--threads >= 1` y `choices` de `--norma`:**
   - Validar `args.threads >= 1` y añadir `choices=[n.value for n in Norma]` en `--norma`, con test unitario.
10. **`P2-2` (`embedder.py` + `test_embedder.py`) — `precision` en CPU y validación de `_to_embedded_texts`:**
    - Evitar que `BgeM3Embedder.precision` reporte `"fp16"` en `device == "cpu"` y validar `len(fila_densa) == self.dim` y `math.isfinite` en `_to_embedded_texts`, con test unitario.

**Verificación final obligatoria de Hydrogen:** ejecutar `make check` y `RERANK_TAU=0.5 make check` en verde, comprobar `git diff --stat` confirmando que no se ha tocado ninguna ruta protegida, y reportar el resumen al Orquestador.
