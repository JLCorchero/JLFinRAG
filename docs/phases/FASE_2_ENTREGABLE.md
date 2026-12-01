# Fase 2 — Entregable: Búsqueda Híbrida (Qdrant) + Reranker

- **Fecha:** 2026-12-01 · **Rama:** `fase-2-retrieval` · **Run Orca:** `run_c0b2d86477dc`
- **Orquestador:** Opus 5.5 · **Implementadores:** Haiku 5.5 (T2.1), DeepSeek V4 Pro vía OpenCode (T2.2–T2.4, hasta agotar
  la cuota mensual), Gemini 4 Hydrogen (corrección de T2.4, T2.5–T2.8)
- **Plan:** `docs/phases/FASE_2_PLAN_TICKETS.md` rev. 3.1 (pre-auditoría Neon `BLOQUEADO` → reauditoría `APROBADO CON
  CONDICIONES`, condiciones integradas antes de implementar)
- **Estado:** implementación completa · pendiente de T2.9 (docs) y de la auditoría de cierre (bucle directo, AGENTS.md §3.4)

## 1. Resultado
`make index` construye en Qdrant una colección versionada a partir de `data/processed/chunks.jsonl` y apunta a ella el
alias `finrag_chunks`. `python -m finrag.retrieval search` devuelve un `RetrievalTrace` válido en los tres modos del
Ablation Study (`dense`, `hybrid`, `hybrid_rerank`).

| Elemento | Valor |
| :--- | :--- |
| Colección activa | `finrag_chunks_3388ebdba866_bge-m3_3b10f0_20261201T075746317983Z` (alias `finrag_chunks`) |
| Puntos indexados | **1.523** (1.688 chunks − 165 considerandos excluidos) |
| Corpus | sha256 `3388ebdb…` (el mismo de la Fase 1, corpus congelado) |
| Vectores | `dense` 1024 (coseno) + `sparse` (pesos léxicos de bge-m3, sin IDF) |
| Primera indexación | **43 min** en CPU (contenedor `ml`, i7-4850HQ de 4 núcleos/8 hilos, fp32) |
| Caché de embeddings | `data/processed/embeddings/93aea9cdf396c1e3.npz` (8 MB; sin pickle). Reindexar ya no recalcula |
| Tests | **371** en el Mac (sin red, pesos ni servidor) + `models` y `corpus` en el contenedor + `qdrant` contra Docker |

### Humo sobre el corpus real (T2.8)
8 consultas sobre artículos **secundarios** (una por norma; los emblemáticos se reservan para el dataset dorado), τ = 0.
Rango del artículo esperado en el top-5 (`—` = no aparece):

| Consulta | `dense` | `hybrid` | `hybrid_rerank` |
| :--- | :---: | :---: | :---: |
| smoke-1 · AI Act art. 4 (alfabetización en IA) | 3 | — | **1** |
| smoke-2 · DORA art. 12 (copias de seguridad) | 1 | 2 | 2 |
| smoke-3 · RTS 2024/1774 arts. 6–7 (cifrado y claves) | 1 | 1 | 1 |
| smoke-4 · RTS 2024/1772 arts. 8–9 (umbrales de incidente grave) | 2 | 2 | 2 |
| smoke-5 · RTS 2024/1773 art. 5 (riesgos antes de contratar TIC) | — | — | **1** |
| smoke-6 · MiCA art. 70 (custodia de fondos de clientes) | 1 | 4 | 1 |
| smoke-7 · RTS MiCA 2025/305 art. 6 (blanqueo en la solicitud) | — | — | — |
| smoke-8 · CBE 5/2012 norma 3 (publicación de tipos y comisiones) | 1 | 1 | 1 |
| **Aciertos top-5** | 6/8 | 5/8 | **7/8** ✅ (criterio ≥ 7/8) |

- El reranker rescata dos consultas que la etapa 1 no encontraba (smoke-1 y smoke-5) y las lleva al rango 1. Es un indicio,
  **no una métrica**: con 8 consultas no hay potencia estadística. Las métricas con IC95 son de la Fase 4.
- En este humo, `hybrid` sin reranker no mejora a `dense` (5/8 frente a 6/8). Es una hipótesis que el ablation de la Fase 4
  confirmará o descartará con 80 casos; no se toca nada por 8 consultas.
- **smoke-7:** ver §6 (análisis pendiente de confirmar con la traza).
- Filtro por norma (smoke-5 con `normas=[DORA_RTS_ICT_CONTRACTS]`): excluye correctamente las demás normas ✅.
- **Truncado del reranker** (consulta + pasaje, 160 pares candidatos): 3 pares superan 512 tokens; 0 superan 640.

### Latencias (`bench`, contenedor `ml`, CPU, fp32, 8 consultas × 3 repeticiones, `hybrid_rerank`)
Máquina de medida: i7-4850HQ (Haswell, 2013) dentro de Docker Desktop. **No es representativa de HF Spaces**, pero sí da el orden de magnitud.

| Hilos | `max_length` | embed p50/p95 (ms) | search p50/p95 (ms) | rerank p50/p95 (ms) | total p50/p95 (ms) | RSS pico |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 4 | 512 | 352 / 532 | 22 / 35 | 42.297 / 56.091 | 42.664 / 56.584 | 4,5 GB |
| 4 | 640 | 384 / 702 | 22 / 36 | 45.326 / 69.468 | 45.728 / 69.825 | 4,6 GB |
| 2 | 512 | 487 / 566 | 16 / 25 | 57.439 / 62.377 | 57.928 / 62.950 | 4,5 GB |
| 2 | 640 | 491 / 600 | 16 / 26 | 56.675 / 63.976 | 57.191 / 64.475 | 4,5 GB |

- **El cuello de botella es el reranker:** más del 98 % del tiempo. Embedding y búsqueda suman < 1 s. Un cross-encoder de
  568 M parámetros en fp32 sobre 20 pares de hasta ~500 tokens son del orden de 10 TFLOP por consulta, coherente con
  ~40–60 s en una CPU de 2013.
- **512 frente a 640:** la diferencia de latencia está dentro del ruido (con 2 hilos, p50 57,4 s frente a 56,7 s) y 640
  elimina el truncado (3 → 0 de 160 pares). **Decisión del Orquestador (D7): `rerank_max_length = 640`.**
- **La regla de los 4 s se supera ampliamente** (P95 del retrieval ≈ 63 s con 2 hilos). Ver §6: el riesgo de latencia pasa a
  ser el primer punto de la Fase 3.

Regla acordada (plan T2.8): si con 2 hilos el P95 del retrieval supera **4 s**, se propone el paso (2) de ADR-001 (reranker
ONNX INT8) como ticket de la Fase 3/4, con su ADR.

## 2. Decisiones
### Tomadas por el usuario (consultadas)
| # | Decisión | Motivo |
| :--- | :--- | :--- |
| D1 | RRF nativo de Qdrant con **k = 60** (Qdrant usa k = 2 por defecto) | Valor estándar de la literatura; k = 2 premia demasiado el primer puesto de cada rama |
| D2 | Traza por rama con **una sola `query_batch_points`** (densa + dispersa + fusionada) y búsqueda exacta | La fusión nativa no devuelve puntuaciones por rama y el Inspector de Evidencia las necesita |
| D3 | **FlagEmbedding** para bge-m3 y el reranker, **fp32** por defecto | Implementación de referencia; fp32 evita desalinear la caché con las consultas y τ |
| D4 | Se indexan artículos, normas, anexos UE y disposiciones BdE; **se excluyen los considerandos** | ADR-001; los anexos y las disposiciones son vinculantes |
| D10 | **Modelos solo en Linux (Docker)**: `torch` y `FlagEmbedding` con marcador `sys_platform == 'linux'` | El Mac de desarrollo es Intel y torch ya no publica versiones para macOS Intel. Además, el entorno de modelos es el mismo que HF Spaces |
| — | Roles definitivos y auditoría con bucle directo Neon → Hydrogen bajo rutas protegidas | Ahorro de tokens de coordinación (AGENTS.md §2–3) |

### Tomadas por el Orquestador
- **D5** Colecciones `finrag_chunks_{sha12}_{slug}_{subset}_{ts}` + alias con cambio atómico (*blue-green*). Poda y rollback
  por **familia** (modelo + subconjunto indexado), independientes del sha del corpus.
- **D6** `normalize_articulo` en el contrato `QueryFilters` ("Norma 5.ª" → "5", "19.4.b" → "19", "43 bis.2" → "43 bis").
- **D7** El reranker puntúa `embedding_text` (cabecera jerárquica + texto literal); `max_length` provisional 512 (§1).
- **D8** Caché `.npz` de embeddings con clave que incluye sha del corpus, modelo, precisión, longitud máxima y subconjunto.
- **D9** τ no se calibra en la Fase 2: `hybrid_rerank` exige τ explícito (calibración en la Fase 4 solo con `calibration`).
- Consulta sin términos dispersos (p. ej. "???"): búsqueda densa y RRF calculado en Python, porque Qdrant documenta que
  `RrfQuery` necesita 2+ prefetches.

## 3. Archivos tocados
- **Nuevos:** `backend/src/finrag/retrieval/` (`config.py`, `filters.py`, `embedder.py`, `embedding_cache.py`,
  `indexer.py`, `search.py`, `reranker.py`, `pipeline.py`, `__main__.py`, `__init__.py`), `backend/tests/retrieval/`
  (fakes, 9 ficheros de tests y `smoke_queries.yaml`), `docker-compose.yml`, `docker/ml.Dockerfile`, `.dockerignore`.
- **Modificados:** `backend/src/finrag/contracts/retrieval.py` (solo `normalize_articulo` + validador, autorizado en el
  plan), `contracts/__init__.py`, `pyproject.toml` / `uv.lock` (qdrant-client 1.20.0, numpy, pydantic-settings; torch
  solo-CPU y FlagEmbedding solo en Linux), `Makefile`, `.env.example`, `AGENTS.md`, `MEMORY.md`.

## 4. Comandos ejecutados
```bash
make check                       # 371 passed, 6 deselected (Mac, sin torch)
make qdrant-up                   # Qdrant v1.20.2
make ml-build                    # contenedor ml: torch 2.15.0+cpu, FlagEmbedding
make index                       # IndexReport: 1523 puntos, 165 excluidos, 2592 s
docker compose run --rm ml uv run pytest -m models -o addopts="-q --strict-markers"     # embedder y reranker reales
docker compose run --rm ml uv run pytest backend/tests/retrieval/test_smoke_real.py -m "models and corpus" -o addopts="-q --strict-markers -s"   # 2 passed (7/8)
uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"                                       # 1 passed
docker compose run --rm ml uv run python -m finrag.retrieval bench --device cpu --threads {4,2} --repeat 3 --rerank-max-length {512,640} --json
```

## 5. Incidencias del proceso
- **Mac Intel sin wheels de torch** (primer intento de T2.1): Haiku activó la contingencia cerrada y no forzó versiones →
  decisión D10 del usuario.
- **Cuota de OpenCode Go agotada** a mitad de la corrección de T2.4 → el usuario eligió a Gemini 4 Hydrogen, que pasa a ser
  el implementador definitivo.
- **Fallo de diseño detectado en la revisión de T2.4:** la poda y el rollback filtraban por el sha del corpus (el rollback no
  habría servido tras reingestar y la poda habría llenado Qdrant Cloud Free). Corregido agrupando por familia.
- **Seguridad detectada en la revisión de T2.3:** la caché se cargaba con `allow_pickle=True`; corregido (ids como texto,
  sin pickle).

## 6. Limitaciones y deuda conocida
- **smoke-7** (blanqueo en la solicitud de autorización de un CASP) falla en los tres modos. **Confirmado con la traza**
  (`hybrid_rerank`): top-5 = MiCA art. 62.3, art. 63.6-8, art. 60.7, art. 62.2 y RTS 2025/305 art. 1. El sistema devuelve el
  artículo base de MiCA (art. 62: contenido de la solicitud de autorización de un CASP, que incluye la información de
  prevención del blanqueo) en lugar de su RTS de desarrollo. Es una **ambigüedad legítima entre norma y RTS**, no un
  fallo de retrieval. Los criterios del humo no se cambian a posteriori (sigue contando como fallo). Lección para el
  dataset dorado: las preguntas deben dejar claro si buscan la norma base o el RTS, o aceptar ambos.
- **Puntuaciones del reranker muy comprimidas** en la parte alta: en smoke-7, los 5 finales puntúan entre 0,973 y 0,994.
  Calibrar τ (Fase 4) con un reranker que puntúa casi todo cerca de 1 puede ser difícil. Hay que vigilarlo en la
  calibración y valorar el margen entre el 1.º y el k-ésimo como señal adicional.
- `hybrid` ≤ `dense` en el humo (ver §1): se evaluará en el ablation de la Fase 4.
- **Latencia del reranker en CPU (riesgo principal, P1 para la Fase 3):** ~57 s de p50 con 2 hilos en la máquina de
  desarrollo, frente a un presupuesto de 8 s extremo a extremo. ONNX INT8 por sí solo (2–4×) no basta. Opciones a decidir
  con el usuario y un ADR al empezar la Fase 3, **midiendo antes en hardware equivalente al de HF Spaces**:
  (a) ONNX INT8 + menos candidatos (20 → 10, validado con el ablation); (b) un reranker más pequeño y multilingüe, si su
  licencia lo permite; (c) longitud de pasaje menor; (d) aceptar más latencia como limitación documentada. Las
  combinaciones se validan siempre contra Recall@5 en la Fase 4.
- La primera indexación en CPU tarda unos 43 min; está mitigado con la caché de embeddings.
- Se hereda de la Fase 1: DORA en versión original y 9 fórmulas en imagen no citables.

## 7. Auditoría
> PENDIENTE: auditoría de cierre con el bucle directo (Neon → Hydrogen → informe a Opus), AGENTS.md §3.4.
