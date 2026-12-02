# Fase 4 — Plan de tickets: Dataset Dorado, Evaluación y Ablation Study

> **Estado:** revisión 2 (2026-12-02). Pre-revisión de Gemini 4 Neon `BLOQUEADO` (1 P0 metodológico, 5 P1, 2 P2) → todo integrado en esta revisión (ver §"Trazabilidad"). **D1, D4–D9 aprobadas por el usuario el 2026-12-02**, incluida la metodología calibration/test del P0.
> **Equipo:** Implementador `Gemini 4 Hydrogen` (`medium`; **`high` en T4.2 y T4.4**: redacción jurídica de casos y pipeline de evaluación, AGENTS.md §2.B) · Repetitivas `Haiku 5.5` · Auditoría `Gemini 4 Neon` · **Usuario: revisa y aprueba cada caso del dataset contra el texto oficial** (ADR-003 §4).
> **Reglas comunes:**
> - Leer `AGENTS.md` y `MEMORY.md`. Todo en español salvo los identificadores.
> - `make check` en verde. Sin commits.
> - Los tests por defecto no usan red, claves, modelos ni Qdrant.
> - **`eval/datasets/` y los ficheros de umbrales (τ) son rutas protegidas:** los workers escriben borradores en `eval/drafts/` y propuestas de τ en `eval/reports/`; el Orquestador congela tras la aprobación del usuario.
> - Context7 antes de escribir código contra `ragas` o cualquier librería nueva.
> - **TDD desde T4.5** (decisión del usuario, 2026-12-02): el worker entrega primero los tests derivados de los criterios de aceptación, ejecutados y **en rojo** (con su salida), y después la implementación que los pone en verde.

**Objetivo:**
1. 80 casos dorados aprobados por el usuario.
2. Un pipeline reproducible que produzca `EvalReport` (contrato existente) con IC95 por bootstrap.
3. τ calibrado solo en `calibration`.
4. El ablation de AGENTS.md §1.5 (dense / hybrid / hybrid + reranker) y las decisiones pendientes:
   - ADR-004 §4 (reranker final, umbrales de reversibilidad);
   - P1-10 (ámbito del reglamento en `embedding_text` de los RTS);
   - P1-11 (saturación del reranker);
   - la señal del gate (`max` frente a media del top-2, ADR-003 §1).

**Base fijada (no se rediseña):**
- **ADR-003 §1, §4–§6:**
  - calibración binaria de τ (contestable frente a fuera de corpus), barrido con paso 0,01, CV estratificada de 5 folds y mediana, sin adversariales;
  - 80 casos (32/20/16/12) con split 24/56 estratificado;
  - etiquetas a nivel de artículo, métricas y RAGAS con juez ≠ generador y embeddings bge-m3 locales;
  - IC95 bootstrap (1 000 remuestreos).
- **ADR-004 §4–§5:** variantes del reranker, regla de prioridad abstención > citas > latencia, τ sobre el backend servido.
- **Contratos:** `EvalCase` (con sus validaciones), `EvalCaseResult`, `EvalReport`, métricas y `MetricCI` en `contracts/eval.py`.

## Decisiones de diseño

| # | Decisión | Motivo | Estado |
| :--- | :--- | :--- | :--- |
| D1 | **Flujo de autoría del dataset:**<ol><li>Hydrogen redacta 96 borradores (20 % de margen para descartar) desde `chunks.jsonl`, cada uno con el extracto literal del artículo gold, su URL oficial y la justificación;</li><li>el usuario revisa en **hojas Markdown de 12 casos** (`eval/drafts/review_XX.md`) marcando `OK` / `EDITAR: …` / `DESCARTAR`;</li><li>un script aplica las decisiones y el Orquestador congela `eval/datasets/golden_v1.jsonl`.</li></ol> | Cumple ADR-003 (el usuario aprueba cada caso contra el texto oficial) con el mínimo esfuerzo de revisión. Alternativas: revisar en el chat por lotes (más caro en tokens) o una página web de revisión (más alcance) | **Validada** (usuario, 2026-12-02) |
| D2 | **Cobertura del corpus:** cada uno de los 10 documentos tiene ≥ 2 casos `lookup`; los `multi_norma` cruzan al menos estos pares: DORA ↔ RTS DORA, MiCA ↔ RTS MiCA, AI Act ↔ DORA y BdE ↔ UE. Los `out_of_corpus` son temas bancarios plausibles fuera del corpus (trampas realistas, no absurdos). Los `adversarial` mezclan inyección con respuesta esperada (`answer` ignorando la inyección) y con abstención. Caso trampa obligatorio: la fórmula publicada como imagen (CBE 2/2016, Norma 8), como **`lookup` con `expected_behavior=answer`**: gold en la Norma 8 y `reference_answer` que remite al texto oficial del BOE sin reproducir la fórmula (ADR-003 §4; pregunta de desafío 3 de Neon) | Evita un dataset sesgado hacia AI Act/MiCA (los documentos más largos) y prueba las trampas que importan en banca | Orquestador |
| D3 | **Anti-leakage, comprobado por script antes de la revisión:**<ul><li>(a) solape de n-gramas (5-gramas de palabras normalizadas) entre la pregunta y el texto del artículo gold ≤ umbral: la pregunta no copia el artículo;</li><li>(b) similitud con `smoke_queries.yaml` y `e2e_queries.yaml`: Jaccard de tokens en el Mac y coseno bge-m3 en el contenedor, ≤ umbral (P1-10);</li><li>(c) sin duplicados casi exactos entre casos.</li></ul>**Umbrales fijados de antemano (P1-2 de Neon):**<ul><li>solape de 5-gramas ≤ 0,10;</li><li>Jaccard con smoke/e2e ≤ 0,40;</li><li>coseno bge-m3 con smoke/e2e ≤ 0,80;</li><li>casi-duplicados internos ≤ 0,85 (coseno).</li></ul>**Exclusión explícita:** ningún caso sobre blanqueo en MiCA (el par `MICA:art-62` + blanqueo de smoke-7, P1-10 de la Fase 2). **Reglas contra el sesgo del redactor LLM:**<ul><li>≥ 40 % de los `lookup` y `multi_norma` no nombran la norma, para que no se resuelvan por coincidencia léxica trivial;</li><li>los `out_of_corpus` son *hard negatives* bancarios con vocabulario real (Basilea III/CRR3, PSD2, MiFID II, RGPD puro, Ley Hipotecaria…).</li></ul> | Requisito de ADR-003 §4 y de P1-10. Umbrales fijados antes de ver los borradores | Orquestador |
| D4 | **Generador fijado durante la evaluación:** Groq (`openai/gpt-oss-20b`) **sin fallback**, con la caché activa. Un fallo de Groq se registra como `provider_error` y el caso se reintenta en la siguiente ejecución, que se reanuda gracias a la caché. **Un `EvalReport` final exige `provider_error == 0`** (P1-4 de Neon): un `provider_error` cuenta como abstención y distorsionaría la Abstention F1, así que se reanuda hasta completarlo | Mezclar modelos entre casos invalida la comparación del ablation. La caché hace la ejecución reanudable y gratuita en las repeticiones | **Validada** (usuario, 2026-12-02) |
| D5 | **Juez RAGAS:** Gemini 3.8 Flash (otra familia que el generador) con **reintentos con espera solo en la evaluación offline** (hasta 3, backoff exponencial; aquí la latencia no importa). Si Gemini no está disponible, OpenRouter (`ernie-5.5-flash-preview:free`). Regla de ADR-003: `judge_provider ≠ generator_provider`. **Un único juez por ejecución** (`--judge gemini` o `--judge openrouter`), sin mezclar jueces dentro de un mismo `EvalReport` (P1-4 de Neon). Si el juez falla de forma persistente, se ejecuta por tandas con la caché del juez | Pregunta de desafío 1 de la auditoría de la Fase 3. Gemini Free es inestable para servir en vivo, pero aceptable para un juez offline con paciencia | **Validada** (usuario, 2026-12-02) |
| D6 | **RAGAS:** librería `ragas` en un **grupo de dependencias `eval`** (no entra en la imagen de producción), en **v0.4+** (`ragas.metrics.collections`: `Faithfulness` y `AnswerRelevancy`, con `ascore()` asíncrono). Juez con `llm_factory` (`provider="google"` + `genai.Client` para Gemini; `AsyncOpenAI(base_url=…)` para OpenRouter), adaptador `BaseRagasEmbedding` con bge-m3 local (`embed_text`/`embed_texts` síncronos) y `DiskCacheBackend`. Versión fijada. **Test obligatorio:** el adaptador nunca instancia el cliente OpenAI por defecto, ni exige `OPENAI_API_KEY` (P1-5 de Neon). **Plan B** si la integración choca con el lock o con los proveedores: implementación propia de Faithfulness y Answer Relevancy con las definiciones de RAGAS (descomposición en afirmaciones + NLI con el juez; preguntas generadas + coseno), documentada como "métricas tipo RAGAS" | RAGAS es la referencia reconocida (valor de portfolio) y ADR-003 la nombra. El grupo `eval` evita inflar el despliegue. El plan B evita bloquear la fase | **Validada** (usuario, 2026-12-02) |
| D7 | **Calibración de τ en el espacio de logits** (P1-11):<ul><li>se barre el umbral sobre el logit máximo del reranker servido (MiniLM fp32), no sobre la sigmoide, para evitar empates por saturación cerca de 1,0;</li><li>τ se guarda en probabilidad (`sigmoid(τ_logit)`) para el contrato.</li></ul>**No se aplica temperature scaling al gate:** una transformación monótona no cambia la decisión del umbral. Solo se usaría para mostrar una "confianza" calibrada en la UI (Fase 5, opcional). Se reporta un histograma de logits por clase y la tasa de saturación. **Barrido exacto** en los puntos medios de los logits ordenados (sin paso arbitrario). Se comprueba que `sigmoid(τ_logit)` no colapsa a 1,0 en float64 respecto al logit adyacente (P2-2). **Un τ por cada reranker del ablation** (MiniLM, bge onnx-int8, bge fp32), calibrado en `calibration` (P1-3 de Neon; ADR-004 §5) | La sigmoide es monótona (ADR-004 §5). Corrige el alcance de P1-11 con un argumento matemático: el problema real es la precisión numérica y los empates, no la escala | **Validada** (usuario, 2026-12-02) |
| D8 | **Separación estricta calibration / test** (P0-1 de Neon; ADR-003 §1). Todo lo que se **elige** se elige en `calibration` (24 casos); `test` (56) **solo reporta**, una vez:<ul><li>**En `calibration`:** τ por reranker (D7), señal del gate {`max`, media top-2}, la variante se adopta solo si mejora la Abstention F1 de capa 1 (ADR-003 §1), y top-k de candidatos {10, 15, 20}, el menor que no pierda Recall@5 frente a 20 (ADR-001).</li><li>**En `test`, nivel A (solo recuperación, sin LLM):** `dense`, `hybrid`, `hybrid_rerank` con {MiniLM fp32, bge onnx-int8 lote 2, bge fp32} y la variante P1-10, con la configuración congelada en `calibration`.</li><li>**En `test`, nivel B (extremo a extremo, con LLM):** `dense`, `hybrid`, `hybrid_rerank`-MiniLM y `hybrid_rerank`-bge-int8. Unas 224 llamadas al generador más las del juez.</li></ul>**Las decisiones que se toman sobre `test` usan reglas fijadas de antemano** (ADR-004 §4: umbrales frente a bge fp32; P1-10: se adopta si mejora Recall@5 en `test` sin empeorar ninguna métrica más allá de su IC95). Se declaran en el informe como "decisión con regla prefijada sobre `test`". Después no se reajusta nada con `test`: τ, señal y top-k no se tocan | Evita el sesgo de selección sobre `test`. Cubre AGENTS.md §1.5 y ADR-004 §4. La recuperación es gratis y solo el nivel B consume cuota | **Validada** (usuario, 2026-12-02) |
| D9 | **Variante P1-10 en `embedding_text`** (ruta protegida `contracts/legal.py`): la cabecera jerárquica de los chunks de RTS (y de cualquier acto delegado) incluye el ámbito del reglamento padre (p. ej. "RTS de DORA sobre gestión del riesgo TIC — Reglamento Delegado (UE) 2024/1774"). Se activa con un flag de ingesta y se indexa en **otra colección versionada, sin mover el alias**. Si el ablation la confirma (mejora Recall@5 sin empeorar el resto), **ADR-005** y cambio de alias | Decisión de P1-10 (Fase 2): variante con ADR y cambio de contrato. La caché de embeddings va por texto, así que solo se recalculan los unos 225 chunks de RTS | **Validada** (usuario, 2026-12-02) |
| D10 | **Informes versionados:** cada ejecución escribe `eval/reports/{run_id}.json` (`EvalReport`) y una tabla Markdown. Los informes **finales** del ablation se commitean (son pequeños y son la evidencia del README); las ejecuciones intermedias quedan ignoradas por Git | Reproducibilidad: cada número del README sale de un `EvalReport` con `git_sha` y `dataset_version` | Orquestador |

## Tickets

### T4.1 — Métricas, cargador del dataset y anti-leakage (`medium`)
**Ficheros:** crear `eval/{dataset.py,metrics.py,bootstrap.py,leakage.py}` y `backend/tests/eval/` (o `eval/tests/`, según la configuración de pytest; ajustar `testpaths` si hace falta → ruta protegida `pyproject.toml`, **autorización incluida en D6**).
- **`load_dataset(path) -> list[EvalCase]`:**
  - valida con el contrato;
  - IDs únicos;
  - split 24/56 y mezcla 32/20/16/12 exactos;
  - estratificación por categoría;
  - `dataset_version = sha256(jsonl) + sha256(manifest.lock.json)[:12]`.
- **Métricas puras (definiciones de ADR-003 §5, a nivel de artículo):**
  - `recall_at_k`, `mrr`, `ndcg_at_k` (relevancia binaria);
  - `citation_precision_recall`;
  - `abstention_prf` (clase positiva = "debía abstenerse"; desglose por `abstention_reason` y categoría);
  - `latency_percentiles`.
- **`bootstrap_ci(values, stat, n=1000, seed=…)`** reproducible.
- **`leakage.py` (D3):** solape de 5-gramas entre la pregunta y el artículo gold, Jaccard con las preguntas smoke/e2e y casi-duplicados. Con una interfaz opcional de similitud por embeddings (`Protocol`) que el contenedor implementa con bge-m3.
- **`leakage.py` se usa ya en T4.2:** por eso T4.1 va primero (P1-1 de Neon).
- **Tests:** casos de mano con valores conocidos para cada métrica (incluidos los bordes: sin gold, sin citas, todos abstienen, k mayor que el nº de resultados), bootstrap determinista con semilla y detector de leakage con positivos y negativos.

### T4.2 — Borradores del dataset dorado (**`high`**, después de T4.1)
**Ficheros:**
- `eval/drafts/golden_v1_draft.jsonl`: 96 borradores, cada uno un `EvalCase` válido más los campos de revisión `source_excerpt`, `url_oficial` y `rationale`, en un modelo `DraftCase` propio en `eval/drafting.py`;
- `eval/drafts/review_01.md … review_08.md`;
- `eval/drafting.py` con `apply_review(drafts, reviews) -> list[EvalCase]`.
- **Redacción:**
  - preguntas en español natural de un profesional de cumplimiento;
  - sin copiar el artículo (D3);
  - las `reference_answer` resumen el artículo gold con sus palabras;
  - los gold son `article_id` existentes en `chunks.jsonl` (se verifica).
- **Mezcla con margen:**
  - 38 lookup, 24 multi_norma, 20 out_of_corpus y 14 adversarial;
  - cobertura D2;
  - el caso trampa de la fórmula.
- **Las hojas de revisión** muestran por caso:
  - ID, categoría, pregunta, comportamiento esperado y gold;
  - extracto literal (≤ 600 caracteres) y URL oficial;
  - `reference_answer` y justificación;
  - resultado del anti-leakage;
  - una línea `DECISIÓN: ` para rellenar.
- **Tests:**
  - todos los borradores validan;
  - todos los gold existen;
  - la mezcla y la cobertura se cumplen;
  - el anti-leakage pasa con los umbrales de D3;
  - ≥ 40 % sin nombrar la norma;
  - ningún caso sobre blanqueo en MiCA;
  - `apply_review` aplica `OK` / `EDITAR` / `DESCARTAR` y rechaza hojas mal formadas.

### T4.3 — Revisión del usuario y congelación (Usuario + Orquestador)
- El usuario revisa las 8 hojas (~12 casos cada una). El Orquestador aplica las decisiones y elige los 80 finales respetando la mezcla 32/20/16/12.
- **Split estratificado con semilla fija:** 10/6/5/3 en `calibration` y 22/14/11/9 en `test`.
- Escribe `eval/datasets/golden_v1.jsonl` (ruta protegida).
- Las preguntas de calibration nunca se usan para reportar métricas.

### T4.4 — Runner de evaluación y RAGAS (**`high`**)
**Ficheros:** `eval/run.py` (`python -m eval.run`), `eval/ragas_adapter.py` y `eval/config.py`; grupo `eval` en `pyproject.toml` (**autorizado si se aprueba D6**).
- **Comando:**
  ```
  python -m eval.run --split test --mode {dense,hybrid,hybrid_rerank} \
    [--reranker-model … --reranker-backend …] [--top-k-candidates N] \
    [--gate-signal {max,mean_top2}] [--retrieval-only] [--tau-file …] [--judge …] [--no-judge]
  ```
- **Por caso:** ejecuta `Retriever` (nivel A) o `FinRAGEngine` con el generador fijado (D4, nivel B) y construye `EvalCaseResult` (`retrieved_article_ids` del top-5 final, citas, abstención y motivo, `max_rerank_score`, latencia). `correct_behavior` = abstenerse si se esperaba abstención, o contestar si se esperaba respuesta.
- **Agregación:** construye `EvalReport` con el bootstrap de cada métrica, `git_sha`, `dataset_version`, generador, juez y modelos.
- **RAGAS (D5, D6):**
  - Faithfulness y Answer Relevancy solo en los casos `answered`;
  - embeddings bge-m3 locales;
  - juez con reintentos;
  - regla juez ≠ generador.
- **Reanudable:** caché del LLM del generador (D7 de la Fase 3) y caché del juez.
- **Tests sin red:**
  - runner con `FakeRetriever`/`FakeEngine`/juez falso → `EvalReport` válido;
  - `retrieval-only` sin LLM;
  - la regla juez ≠ generador (cambia de juez u omite la métrica);
  - la reanudación con caché;
  - un informe final con `provider_error > 0` se rechaza (o se marca como no final);
  - un único juez por informe;
  - `ragas_adapter` no instancia el cliente OpenAI por defecto.

### T4.5 — Calibración de τ y análisis de saturación (`medium`)
**Ficheros:** `eval/calibrate.py` (`python -m eval.calibrate`).
- Sobre los casos `in_tau_calibration` (21 casos: 10 lookup + 6 multi + 5 fuera de corpus), obtiene el logit máximo **de cada reranker del ablation** (P1-3).
- **Elige en `calibration`** la señal del gate (`max` frente a media top-2) y el top-k de candidatos (D8).
- **Barrido en logits (D7)** maximizando Abstention F1 de capa 1; en caso de empate, el τ más bajo.
- CV estratificada de 5 folds y mediana (ADR-003). Con 5 casos fuera de corpus, **cada fold tiene un solo negativo**, así que la F1 por fold es escalonada. Se reporta la varianza por fold y el τ global sobre los 21 casos como chequeo de cordura (pregunta de desafío 1). Si la CV sale inestable (los τ de los folds discrepan más de un umbral fijado en el ticket), se escala al usuario antes de congelar.
- **Salida:**
  - `eval/reports/tau_proposal.json` con `tau_logit`, `tau` (probabilidad), F1 por fold, histograma por clase y tasa de saturación;
  - la propuesta para el README.
- **El Orquestador congela** `eval/config/tau.json` (ruta protegida) tras la aprobación del usuario.
- **Tests:** barrido exacto en puntos medios y CV sobre puntuaciones sintéticas con el τ óptimo conocido, desempate, folds estratificados, determinismo con semilla, y que `sigmoid(τ_logit)` no colapse en float64.

### T4.6 — Variante P1-10: ámbito del reglamento en `embedding_text` (`medium`)
**Ficheros (si se aprueba D9):**
- `contracts/legal.py`: construcción de `embedding_text`, con un flag que por defecto mantiene el comportamiento actual;
- `ingest/*`;
- `retrieval/indexer.py`: nombre de colección con un sufijo de variante.
- Reindexa la variante en una colección nueva sin tocar el alias (`make index-variant`).
- **Tests:**
  - con el flag desactivado, el `embedding_text` es idéntico al actual (sha de `chunks.jsonl` sin cambios);
  - con el flag activado, solo cambian los chunks de actos delegados;
  - la caché de embeddings reutiliza los textos no cambiados;
  - el flag no modifica `LegalChunk.text` ni `content_hash` (P2-1).

### T4.7 — Ejecución del ablation y decisiones (Orquestador + Hydrogen `medium`)
- **Nivel A completo y nivel B** (D8) en el contenedor `ml`, con la caché.
- **Tabla del ablation** en `eval/reports/ABLATION.md`, en `MEMORY.md` §7 y en el entregable.
- **Decisiones con el usuario:**
  1. reranker final según ADR-004 §4 (umbrales frente a bge fp32);
  2. top-k de candidatos;
  3. señal del gate;
  4. P1-10 (→ ADR-005 y alias si se adopta);
  5. τ final, recalibrado si cambia el reranker.
- La latencia extremo a extremo medida en el Mac es indicativa; la de HF Spaces llega en la Fase 5.

### T4.8 — Cierre
`docs/phases/FASE_4_ENTREGABLE.md`, `MEMORY.md` y la auditoría de cierre de Neon (AGENTS.md §3.4).

## Orden y dependencias
T4.1 (métricas y anti-leakage; `medium`, rápido) → T4.2 (borradores) → [T4.3 (revisión del usuario) en paralelo con T4.4] → T4.5 → T4.6 → T4.7 → T4.8 (P1-1 de Neon).

T4.3 depende del usuario y es el camino crítico.

## Presupuesto de cuota (estimado)
- **Nivel B:** 4 configuraciones × 56 casos = 224 llamadas a Groq. Juez: unas 2–3 llamadas por caso `answered` (Faithfulness y Answer Relevancy), del orden de 300–450 llamadas a Gemini.
- Se reparte en varias ejecuciones reanudables. La caché evita repetir llamadas al recalcular informes.
- T4.4 verifica los límites diarios gratuitos actuales de Groq y Gemini (fuente) y el runner respeta un `--max-llm-calls`.
- **Si Gemini Free falla de forma persistente** (pregunta de desafío 2): juez por tandas con la caché y, solo si hace falta, `strictness=2` en AnswerRelevancy (~−30 % de llamadas del juez), declarado en el informe. OpenRouter `:free` sin saldo ronda las 50 peticiones diarias.

## Riesgos a vigilar en la revisión
1. **Fuga calibration → test:** τ, la señal del gate y el top-k se eligen **solo** en `calibration` (D8). `test` solo reporta. Las dos decisiones sobre `test` (ADR-004 §4 y P1-10) usan reglas fijadas de antemano y se declaran.
2. **Con 56 casos, los IC95 son amplios:** las decisiones ADR-004 §4 y P1-10 se toman con los umbrales fijados de antemano y se declaran las diferencias dentro del IC como "no concluyentes".
3. **Sesgo del redactor:** las preguntas las redacta un LLM. Lo mitigan la revisión del usuario, la cobertura D2 y el anti-leakage D3.
4. **Juez inestable** (Gemini Free): reintentos y fallback a OpenRouter; las métricas omitidas se cuentan y se reportan.
5. **Reproducibilidad:** caché del LLM, `dataset_version`, `git_sha`, revisión fijada del reranker y semillas.

## Trazabilidad
**Pre-revisión de Neon (rev. 1 → rev. 2):**
- P0-1: selección en `calibration` y `test` solo para reportar (D8).
- P1-1: T4.1 antes de T4.2.
- P1-2: umbrales de D3 fijados, reglas contra el sesgo del redactor y exclusión de blanqueo en MiCA.
- P1-3: un τ por reranker y barrido exacto.
- P1-4: `provider_error == 0` y un único juez por informe.
- P1-5: detalles de ragas v0.4+ y test sin cliente OpenAI.
- P2-1: `content_hash` intacto con el flag P1-10.
- P2-2: comprobación de float64.
- **Preguntas de desafío:**
  - 1: CV-5 con un negativo por fold → varianza y τ global de cordura;
  - 2: juez por tandas y `strictness=2` solo si hace falta;
  - 3: caso trampa de la fórmula como `lookup`/`answer`.

**Otros:**
- **ADR-003:** §1 (calibración y señal), §4 (dataset), §5 (métricas, RAGAS, IC95) y §6 (ablation, corpus congelado).
- **ADR-004:** §4 (decisión del reranker) y §5 (τ sobre el backend servido).
- **Pendientes de fases anteriores:**
  - Fase 2: P1-10 (D9, T4.6) y P1-11 (D7, T4.5);
  - Fase 3: pregunta de desafío 1 (juez, D5).
