# ADR-004 — Reranker: modelo, backend y presupuesto de latencia

- **Estado:** Aceptado (Fase 3, 2026-12-01) · dos pre-revisiones de Gemini 4 Neon incorporadas (ronda 1: `BLOQUEADO` por P0-1, resuelto en T3.1; ronda 2 y revisión del borrador: `APROBADO CON CONDICIONES`, 0 P0)
- **Decisores:** Usuario (aprobó la enmienda del invariante de AGENTS.md §1, los umbrales de reversibilidad y el SLO dual el 2026-12-01) · Opus 5.5
- **Origen:** P1-9 de la auditoría de la Fase 2 (`docs/phases/audits/FASE_2_auditoria.md`)
- **Implementación:** T3.0–T3.2 (backends, benchmark, higiene del artefacto) · Fase 4 (decisión final por ablation) · Fases 5–6 (precarga, healthcheck, imagen Docker)

## Contexto
- La etapa 2 (AGENTS.md §1.3) reordena con un cross-encoder los 20 candidatos RRF de Qdrant. En la Fase 2, `BAAI/bge-reranker-v2-m3` con `FlagReranker` era **más del 98 % de la latencia** (unos 57 s p50 con 2 hilos en la máquina de desarrollo), frente a un presupuesto extremo a extremo de 8 s.
- `FlagEmbedding` 1.4.2 hace una pasada completa de sondeo del tamaño de lote antes de puntuar (`compute_score_single_gpu`), así que duplica el trabajo. Está confirmado en el código y en las mediciones.
- El despliegue objetivo es HF Spaces Docker Free (2 vCPU, 16 GB, hiberna sin tráfico) a coste 0 €.

## Método de medición
- **Pares fijos:** `backend/tests/fixtures/retrieval/bench_pairs.json`, con las 8 consultas smoke y sus 20 candidatos RRF del índice real. Mide solo el reranker, sin Qdrant ni corpus en CI.
- **`bench-rerank`:**
  - `--threads 2`, `--repeat 3`;
  - calentamiento fuera de p50/p95;
  - registra CPU (modelo y VNNI), `cold_start_ms`, RSS propio y de subprocesos, y aciertos por consulta (artículo esperado en el top-5 tras reordenar).
- **Hardware homogéneo** (P0-1 de Neon, ronda 1): un único job de GitHub Actions (tag `bench-t31-1`) en un AMD EPYC 7763 de 2 vCPU (1 núcleo físico con SMT, sin VNNI), equivalente en orden de magnitud a HF Spaces Free. En la primera medición, una matriz de jobs en CPUs distintas dio una cifra falsa para onnx-int8 top-10 (10,7 s en vez de 21,6 s). Por eso todas las cifras de este ADR salen de un solo runner.

## Resultados (AMD EPYC 7763, 2 vCPU, `bench-t31-1`)

| Modelo | Backend | Top-k | Lote | p50 | p95 | Arranque en frío¹ | RSS | Aciertos top-5 |
|---|---|---|---|---|---|---|---|---|
| bge-reranker-v2-m3 | transformers fp32 | 20 | 8 | 65,3 s | 72,3 s | 64 s | 2,4 GB | 7/8 |
| bge-reranker-v2-m3 | transformers fp32 | 10 | 8 | 34,4 s | 40,2 s | 39 s | 2,4 GB | 6/8 |
| bge-reranker-v2-m3 | onnx-int8 | 20 | 8 | 40,4 s | 45,6 s | 49 s | 3,6 GB | 7/8 |
| bge-reranker-v2-m3 | onnx-int8 | 10 | 8 | 21,6 s | 25,5 s | 31 s | 3,7 GB | 6/8 |
| bge-reranker-v2-m3 | onnx-int8 | 20 | 2 | 36,1 s | 41,6 s | 38 s | 2,9 GB | 7/8 |
| bge-reranker-v2-m3 | onnx-int8 | 20 | 4 | 38,1 s | 43,8 s | 40 s | 3,0 GB | 7/8 |
| bge-reranker-v2-m3 | onnx-int8 per-channel | 20 | 8 | 40,5 s | 45,5 s | 52 s | 2,8 GB | 7/8 |
| **mmarco-mMiniLMv2-L12-H384-v1** | **transformers fp32** | **20** | 8 | **5,8 s** | **6,7 s** | 11 s | **1,2 GB** | **7/8** |
| mmarco-mMiniLMv2-L12-H384-v1 | onnx-int8 | 20 | 8 | 4,7 s | 6,1 s | 11 s | 2,1 GB | 5/8 |
| mmarco-mMiniLMv2-L12-H384-v1 | onnx-int8 | 10 | 8 | 2,5 s | 3,0 s | 8 s | 2,1 GB | 6/8 |

`FlagReranker` (bge, primera medición en runners heterogéneos): 94,0 s con top-20 y 45,3 s con top-10.

¹ `cold_start_ms` = carga del modelo **+ la primera inferencia completa** del top-k. No es solo el tiempo de carga (P2-1 de Neon). T3.2 lo desglosa en `load_ms` y `first_inference_ms`.

**Paridad numérica:**
- transformers frente a FlagReranker: diferencia máxima ≤ 1e-4.
- bge onnx-int8 frente a fp32: diferencia máxima 0,065, media 0,010, Spearman 0,988, top-4 idéntico.

**Lectura por consulta:**
- **Top-10 pierde la consulta de análisis de riesgos.** Su artículo está en los puestos 11–20 del RRF y el reranker lo rescata con top-20.
- **La consulta de blanqueo (smoke-7) falla en todas las configuraciones:** el artículo no llega a los candidatos. Es un fallo de la etapa 1 (P1-10, ablation de la Fase 4), no del reranker.
- **MiniLM INT8 pierde dos consultas más,** con el artículo esperado en los puestos 6 y 7: la cuantización dinámica degrada al modelo pequeño.

**Por qué onnx-int8 de bge ocupa 3 GB** (P2-2 de Neon):
- `quantize_dynamic` solo cuantiza MatMul/Gemm.
- La tabla de embeddings de XLM-RoBERTa (250 k × 1024, unos 256 M parámetros, ~1 GB en fp32) se queda en fp32.
- El *prepacking* de pesos de onnxruntime duplica memoria durante la carga.

## Decisión

### 1. Reranker por defecto (provisional y reversible): `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, transformers fp32, top-20
- Es la única configuración medida por debajo de 8 s de rerank (5,8 s p50 / 6,7 s p95) que no pierde aciertos en smoke frente a bge, con la mitad de RAM.
- **fp32, no INT8:** la cuantización le cuesta 2 de 8 aciertos y solo gana 1,1 s.
- **`max_length` = 512** (límite de posiciones del modelo). Truncado medido con su tokenizer en T3.2 (`overlength-report`, P1-4):
  - **pares (consulta, pasaje) de smoke:** 3 de 160 (1,9 %) superan 512 tokens (p50 394, p95 497, máximo 527); el exceso máximo es de unos 15 tokens;
  - **chunks del corpus por sí solos:** 0 de 1688 superan 512 (p50 324, p95 451, máximo 507);
  - **referencia:** bge con 640 tokens trunca 0 de 160.
  
  El truncado solo aparece al sumar la consulta a los chunks más largos y recorta el final de 3 pasajes por unos pocos tokens.
- **Licencia:** Apache-2.0 en la model card. El conjunto de entrenamiento (mMARCO, derivado de MS MARCO) es de uso no comercial. Es compatible con un portfolio y una demo, pero hay que documentarlo en el README como limitación si el sistema se usara comercialmente.
- **Lote = 2** (perfil `minilm`, tag `bench-minilm-t32-1`, P2-2). Dentro de un mismo runner, con top-20:
  - lote 8: 4,96 s p50 / 5,62 s p95;
  - lote 4: 4,54 s / 5,29 s;
  - **lote 2: 4,41 s / 5,01 s** (−11 %);
  - los 3 con 7/8 aciertos.
  
  Esa ejecución cayó en un AMD EPYC 9V74, unos 14 % más rápido que el 7763 de la tabla, así que solo vale la comparación relativa. En el 7763, el lote 2 equivale a unos 5,2 s p50. La carga del modelo es de unos 4 s (`load_ms`).

### 2. Perfil de calidad configurable: `BAAI/bge-reranker-v2-m3`, onnx-int8, lote 2, top-20
- Es la mejor configuración de bge en CPU (36,1 s, 2,9 GB). Se selecciona con `RERANKER_MODEL` / `RERANKER_BACKEND` / `RERANKER_BATCH_SIZE`.
- **`FlagReranker` queda descartado** por el doble forward. `transformers` fp32 de bge se mantiene como **techo de calidad sin ruido de cuantización** en el ablation (offline y cacheable).

### 3. Top-k de candidatos: 20
- Top-10 pierde un acierto que el reranker sí rescata. Top-20, 15 y 10 se comparan en el ablation de la Fase 4.

### 4. Decisión final en la Fase 4 y criterio de reversibilidad (P1-2)
- **Ablation del reranker sobre el split `test` del dataset dorado**, con 4 variantes:
  - MiniLM fp32;
  - bge onnx-int8 lote 2;
  - bge fp32 (techo de calidad);
  - sin reranker.
- **Métricas:** Recall@5, NDCG@5, Citation Recall, Abstention F1 y p95, como frontera de Pareto calidad–latencia.
- **Regla de prioridad, fijada antes de ver los números:** abstención > citas y recuperación > latencia. En banca regulada, una respuesta incorrecta con apariencia de fiable es peor que una lenta.
- **Umbrales para reabrir la decisión con el usuario** (aprobados por el usuario). La referencia es **bge fp32 (techo de calidad)**, no bge onnx-int8, para que una posible degradación de INT8 no oculte la de MiniLM. Se reabre si MiniLM, frente a bge fp32:
  - cae **más de 3 pp en Abstention F1**; o
  - cae **más de 5 pp en Recall@5 o Citation Recall**.
- **Resolución muestral:** con unos 56 casos en `test` (unos 20 de abstención), 3 pp de Abstention F1 equivalen aproximadamente a un caso. Es un umbral conservador a propósito y se interpreta junto con los IC95 por bootstrap.
- **Si se reabre:**
  - bge onnx-int8 solo se promueve a default si cumple los mismos márgenes frente a bge fp32; en ese caso el SLO de la demo se reescribe de forma explícita.
  - Si tampoco los cumple, antes de aceptar unos 65 s con bge fp32 se evalúa un tercer candidato con licencia permisiva (p. ej. `Alibaba-NLP/gte-multilingual-reranker-base`, Apache-2.0).

### 5. Calibración de τ
- τ se calibra sobre **el modelo y backend exactos que se sirven**, para evitar el desajuste entre entrenamiento y servicio. Un cambio de reranker invalida τ y obliga a recalibrar.
- **Los backends exponen `score_logits()`** (T3.2, P1-3). La sigmoide es monótona, así que el umbral en probabilidad equivale al umbral en logits mientras no sature numéricamente a 1,0, y el contrato `RetrievalTrace` de ADR-003 no cambia. Si se aplica temperature scaling σ(z/T), τ se recalibra sobre la probabilidad escalada. Los logits sirven para:
  - el temperature scaling de P1-11;
  - diagnosticar la saturación cerca de 1,0;
  - medir la divergencia INT8 frente a fp32 **en la frontera de abstención** antes de servir el perfil INT8 (P1-4 de la ronda 1).

### 6. Higiene y reproducibilidad del artefacto
- **El artefacto ONNX lleva `metadata.json`:**
  - modelo y revisión de HF;
  - configuración de cuantización;
  - versiones de onnx, onnxruntime y torch;
  - sha256.
  
  Se valida al cargar, con `SessionOptions` explícitas (`inter_op=1`, secuencial, `ORT_ENABLE_ALL`).
- **Revisión fijada** (P1-1 de la ronda 2, T3.2): `RERANKER_REVISION` fija el commit de HF. En producción, con `HF_HUB_OFFLINE=1`, no se consulta la red y un cambio remoto nunca dispara una reexportación en runtime.
- **La exportación ONNX se hace en el build de la imagen,** nunca en una petición.
- **Fase 6:**
  - test de regresión de puntuaciones en CI (puntuaciones de referencia de pares fijos con tolerancia) para detectar deriva entre la CPU de build y la de runtime;
  - Dockerfile parametrizado para no incluir onnxruntime ni el artefacto de bge si se sirve MiniLM.

### 7. SLO dual (P1-5)
| Entorno | Objetivo extremo a extremo (consulta en caliente) |
|---|---|
| Demo 0 € (HF Spaces Free, 2 vCPU) | p50 ≤ 9 s · p95 ≤ 12 s |
| Referencia de producción (GPU T4/L4) | p95 ≤ 3 s |

- **Presupuesto estimado de la demo** con el default: embedding de la consulta con bge-m3 (~0,5 s) + Qdrant Cloud (~0,2 s) + rerank (5,8 s) + Gemini Flash Free (~1,5–2,5 s) ≈ 8–9 s p50. Se mide de verdad en la Fase 5.
- **El arranque en frío tras la hibernación queda fuera del SLO de consulta.**
  - Los modelos se precargan en el `lifespan` de FastAPI.
  - `/api/health` expone `loading` / `ready`.
  - La UI muestra el progreso por etapas y los prompts de ejemplo precacheados se etiquetan como tales, con opción de ejecutarlos en vivo.
  - El arranque en frío combinado (bge-m3 + reranker) se mide en la Fase 5 frente al límite de arranque de HF Spaces.

## Alternativas descartadas
- **`FlagReranker` (bge):** doble forward; 94 s p50 con top-20.
- **bge con top-10:** pierde un acierto rescatable y sigue en 21,6 s.
- **MiniLM onnx-int8:** −2 aciertos por 1,1 s.
- **Per-channel:** sin ganancia de latencia (ahorra 0,8 GB de RAM: de 3,6 a 2,8 GB). Se reserva por si la cuantización per-tensor mostrara deriva en la frontera de abstención en la Fase 4.
- **`jinaai/jina-reranker-v2-base-multilingual`:** licencia CC-BY-NC-4.0.
- **`BAAI/bge-reranker-base`:** solo inglés y chino.
- **APIs de rerank externas:** rompen el invariante de modelos locales, añaden límites de uso y dependencias de terceros.
- **Cuantización estática, IO binding, podar pasajes por longitud:** complejidad alta o ganancia marginal en CPU; podar sesga contra los artículos largos de DORA y del Reglamento de IA.
- **Relajar el SLO a unos 40 s con bge:** inaceptable como experiencia de demo sin medir antes si MiniLM es suficiente.

## Consecuencias
- **Enmienda de AGENTS.md §1** (aprobada por el usuario y aplicada):
  - §1.1: «Reranker: cross-encoder multilingüe local (CPU/MPS) con interfaz intercambiable; por defecto el elegido por ablation entre `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` y `BAAI/bge-reranker-v2-m3` (ADR-004)».
  - §1.3: «Etapa 2: Cross-Encoder Reranker local (interfaz intercambiable, seleccionado por ablation en ADR-004) reduciendo a top-3/5».
- **D3 de la Fase 2** (`FlagEmbedding` para el reranker) queda sustituida para el reranker. `bge-m3` sigue con `FlagEmbedding` (embedding de la consulta, caché del corpus).
- **Riesgos conocidos de MiniLM** (dominio web y traducción automática de mMARCO):
  - jerga regulatoria;
  - referencias cruzadas entre normas;
  - negaciones y excepciones ("salvo que", "sin perjuicio de");
  - sobreconfianza léxica en consultas fuera de corpus.
  
  Los vigila el ablation (Abstention F1, Citation Recall), con el umbral de reversibilidad del §4.
- **Truncado a 512 tokens:** afecta al 1,9 % de los pares de smoke y a unos pocos tokens por pasaje, pero las excepciones, plazos y umbrales suelen estar al final de los apartados. El ablation lo vigila.
- **Paso a producción comercial sin tocar código:** `RERANKER_MODEL=BAAI/bge-reranker-v2-m3` (licencia sin restricciones de datos de entrenamiento) sobre una GPU T4/L4, recalibrando τ. Así se evita la limitación no comercial de mMARCO y se cumple el SLO de referencia.
- **Valor de portfolio:** la decisión se documenta como un compromiso medido (tabla en un único runner, regla de prioridad fijada de antemano y SLO dual), no como un límite oculto.

---

## Revisión de la Fase 4 (2026-12-04): decisión final por ablation

- **Estado:** Aceptado por el usuario (2026-12-04); pre-revisión de Gemini 4 Neon `APROBADO CON CONDICIONES` (0 P0), con sus P1 y P2 incorporados.
- **Evidencia:** `test` (56 casos), código determinista (T4.8a, verificado con dos pasadas idénticas), τ por reranker calibrado solo en `calibration`, generador Groq `openai/gpt-oss-20b` y juez RAGAS Claude Haiku 5.5.

| Métrica | MiniLM fp32 (A3/B3) | bge onnx-int8 (A4/B4) | bge fp32 (A5) |
|---|---|---|---|
| Recall@5 | 0,875 | **0,925** | 0,913 |
| MRR | 0,817 | **0,963** | 0,958 |
| Abstention F1, capa 1 (nivel A) | 0,757 | **0,769** | 0,741 |
| Abstention F1 extremo a extremo (nivel B) | 0,762 | **0,865** | pendiente (B5) |
| Citation Recall (nivel B) | 0,663 | **0,825** | pendiente (B5) |
| Faithfulness (nivel B) | **0,955** | 0,907 | pendiente (B5) |
| p50 de recuperación (Mac Intel, CPU) | **2,0 s** | 18,4 s | 16,9 s |

### Aplicación de la regla de §4
1. **MiniLM reabre la decisión.** Frente a bge cae −10 pp en Abstention F1 extremo a extremo (umbral −3 pp) y −16 pp en Citation Recall (umbral −5 pp).
   - **Referencia usada:** bge onnx-int8, porque el nivel B no incluyó bge fp32. En el nivel A, int8 iguala o supera a fp32, así que usar int8 no oculta una degradación de MiniLM.
2. **bge onnx-int8 cumple los márgenes frente a bge fp32 en el nivel A:** +1,2 pp en Recall@5 y +2,8 pp en Abstention F1 de capa 1.
   - El margen de Citation Recall frente a fp32 se confirma con **B5** (bge fp32, nivel B), que se ejecuta en cuanto lo permita la cuota diaria de Groq. Al compartir la mayoría de los top-5 con B4, saldrá casi entero de la caché.
   - **Si B5 rompiera el margen** (−5 pp), se reabre con el usuario.

### Decisión
- **Reranker por defecto: `BAAI/bge-reranker-v2-m3`, backend `onnx-int8`, lote 2, top-k 10 y τ = 0,1212** (`eval/config/tau.json`), con señal `max`.
- **MiniLM fp32 pasa a perfil rápido configurable,** para desarrollo y demos en las que prime la latencia, con su propio τ = 0,2765.
- **La variante P1-10 (ámbito del RTS en el texto indexado) no se adopta.** En `test` baja Recall@5 de 0,875 a 0,863 (`test_hybrid_rerank_max_20261203T205713Z_688398` frente a `…201706Z_46c1f5`), y la regla fijada exigía mejorarlo. Queda detrás de su flag.
- **τ propio por backend (§5):** bge fp32 y bge int8 se calibraron por separado en `calibration` y convergen a τ casi idénticos (0,12120 y 0,12124). A5 usó el suyo vía `--tau-file` con backend; no reutilizó el de int8.
- **B5 vigila también Faithfulness:** 0,907 en B4 frente a 0,955 en B3, con IC95 solapados.

### Consecuencias: el SLO de la demo se reescribe (§4 lo exige)
- Con bge INT8 en 2 vCPU, el rerank ronda los **19–22 s** (coherente con `bench-t31-1`). El extremo a extremo en vivo, con LLM sin caché, rondará los 21–23 s de p50. El objetivo anterior (p50 ≤ 9 s) **no se cumple en CPU gratuita**.
- **Nuevo SLO de la demo 0 €:** p50 ≤ 25 s y p95 ≤ 35 s, a validar con medición real en HF Spaces en la Fase 5.
  - UX de progreso por etapas (SSE: recuperando → reordenando → generando → verificando).
  - Ejemplos precacheados, con botón "Ejecutar en vivo".
- **La referencia de producción (GPU, p95 ≤ 3 s) no cambia.**
- **Trabajo de la Fase 5** para reducir la latencia sin tocar `test`:
  1. top-k de candidatos menor (p. ej. 5–8), elegido **solo con `calibration`**;
  2. reordenar en un hilo dedicado con la sesión ONNX precargada;
  3. `max_length=512` en lugar de 640 en bge-int8, evaluado solo con `calibration` (el 1,9 % de los pares supera 512 tokens);
  4. medir en HF Spaces.
- **Regla:** cualquier cambio de top-k, `max_length` o backend obliga a recalibrar τ en `calibration` y a **volver a ejecutar `test` con la configuración que realmente se despliega**. El README nunca reporta métricas de una configuración distinta de la servida.
- **Candidato v2 si HF Spaces supera los 25 s:** `Alibaba-NLP/gte-multilingual-reranker-base` (305 M, Apache-2.0, ~2× más rápido que bge).
- **Si B5 rompiera el margen frente a int8:** antes de renunciar a onnx-int8, se prueba la cuantización por canal (`per_channel=True`, medida en T3.1 con la misma latencia y −0,8 GB de RAM).

## Revisión de la Fase 6 (2026-12-07): medición y regla de latencia
- **Hardware de referencia:** el propio Space de la demo (HF `cpu-basic`, 2 vCPU; ADR-006 v3). El SLO es p50 ≤ 25 s y
  p95 ≤ 35 s, medido con los 56 casos de `test` enviados en serie a `POST /api/query`
  (`scripts/measure_space_latency.py`). La primera redacción preveía un runner de GitHub porque la v2 de ADR-006 no
  tenía backend público.
- **Regla prerregistrada** (antes de ver números): si no se cumple el SLO, se prueba top-k 10 → 5 y, si no basta,
  `max_length` 512 → 384. Cada variante recalibra τ solo en `calibration` y se filtra en nivel A sobre `test`: se acepta
  si Recall@5 ≥ 0,900 y Abstention F1 capa 1 ≥ 0,740. Entre las aceptadas, la más rápida que cumpla el SLO. **La
  ganadora ejecuta también nivel B** y su fila sustituye a la servida en `ablation_manifest.yaml`. Si ninguna se acepta,
  se sirve bge int8 tal cual y se documenta la latencia en la UI y el README.
- **Resultado (T6.6, 2026-12-07):** p50 21,9 s y p95 24,9 s (capa 1: p50 20,8 s; LLM Groq: p50 1,2 s), dentro del SLO
  (`eval/reports/latency_space_bge-int8_k10_20261207.json`). No se prueban variantes: se mantiene
  `bge-reranker-v2-m3` onnx-int8 con top-k 10 y `max_length` 512.
