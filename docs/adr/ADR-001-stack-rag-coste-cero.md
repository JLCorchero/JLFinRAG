# ADR-001 — Stack RAG de coste 0 €

- **Estado:** Aceptado (Fase 0, 2026-11-30) · revisado tras la auditoría de Gemini 4 Neon (P0-3, P1-2, P1-5, P1-6)
- **Decisores:** Usuario (corpus, idioma, split τ) · Opus 5.5 (Orquestador)

## Contexto
FinRAG debe responder preguntas de cumplimiento normativo bancario con citas verificables, coste
estrictamente 0 € y sin tarjeta de crédito (AGENTS.md §1.1). El corpus son 10 textos oficiales en
español (`docs/corpus/catalog.yaml`). El sistema se ejecuta en un portátil (CPU/MPS) y se despliega en
Hugging Face Spaces (CPU, Docker gratuito) con Qdrant Cloud Free (1 GB).

## Decisión

| Componente | Elección | Detalle |
| :--- | :--- | :--- |
| Corpus | 7 textos UE (XHTML oficial vía Cellar) + 3 Circulares BdE (BOE XML consolidado) | AI Act, DORA, MiCA, RTS DORA 2024/1772, 2024/1773, 2024/1774, RTS MiCA 2025/305, CBE 2/2016, 5/2012 (transparencia; sustituye a la 4/2017, que no tiene texto consolidado) y 1/2026 |
| Idioma | Español (versión oficial ES) | Corpus, preguntas del dataset dorado y respuestas en ES |
| Chunking | Por unidad estructural (artículo UE / "Norma" BdE) | Sub-chunk en límites de apartado si supera **400 tokens** (tokenizer de bge-m3); cada sub-chunk conserva `article_id` padre y jerarquía completa (`LegalChunk`) |
| Embeddings | `BAAI/bge-m3` (local) | Un único modelo produce vector **denso (1024, coseno)** y **disperso** (pesos léxicos aprendidos); multilingüe y con buen rendimiento en ES |
| Vector DB | Qdrant (Docker local / Cloud Free 1 GB) | Colección con vectores con nombre `dense` + `sparse`; Query API con `prefetch` (top-20 por rama) + fusión **RRF**; índices de payload en `norma`, `article_id`, `unit_type` |
| Reranker | `BAAI/bge-reranker-v2-m3` (local) | Cross-encoder sobre top-20 → top-5; puntuación normalizada con sigmoide a [0,1] para compararla con τ; interfaz `Reranker` intercambiable |
| LLM | Groq (free tier) desde la Fase 3 (ver «Revisión de la Fase 3»); antes, Gemini 3.8 Flash (Google AI Studio, free tier) | `temperature=0`, Structured Outputs con el esquema `LLMStructuredAnswer` |
| Fallback LLM | Gemini 3.8 Flash → OpenRouter `:free` | Mismo contrato de salida; interfaz `LLMProvider` con cadena de fallback |
| Observabilidad | Arize Phoenix (local, OSS) | Trazas OpenTelemetry por etapa (embed, search, rerank, LLM, verify) |
| Backend | Python 3.12+, `uv`, FastAPI, Pydantic v2, `ruff`, `pytest` | Contratos en `backend/src/finrag/contracts/` |

**Estimación de tamaño:** ~10 docs → del orden de 3–8 k chunks × (1024 × 4 B denso + disperso) ≈
20–60 MB. Cabe holgadamente en el free tier de Qdrant Cloud (1 GB).

**Fuente de los reglamentos UE (decisión del usuario tras la auditoría, P1-6):** se usa la **versión
consolidada vigente** de EUR-Lex cuando existe, que incluye correcciones de errores y modificaciones; si no
existe, se usa la edición original del DOUE. El `doc_id` canónico sigue siendo el CELEX del acto, y la
versión resuelta queda en `data/raw/manifest.json`. Criterio coherente con las circulares del BdE
(versión consolidada del BOE, indexando solo la última versión vigente de cada bloque).

**Vigencia (P0-3; revisado tras la auditoría de la Fase 1, decisión del usuario):** `LegalDocument.fecha_aplicacion`
registra la aplicación general, que no coincide con la publicación. `LegalChunk.fecha_vigencia` indica desde cuándo es
exigible el texto:
- UE consolidado: la más tardía entre la fecha de la versión y `fecha_aplicacion` (p. ej. RTS 2024/1774: versión
  2024-06-25 → vigencia 2024-07-15);
- UE original: `fecha_aplicacion`;
- BOE: fecha de la versión vigente de cada bloque, descartando versiones futuras (*vacatio legis*).
La fecha de la versión consolidada se conserva en el manifest y el Inspector la puede mostrar aparte.

**Texto literal vs texto para embeddings (P1-2):** `LegalChunk.text` es siempre el texto literal, que es
el que muestra el Inspector y sobre el que se calcula `content_hash`. La cabecera jerárquica que mejora el
retrieval solo se antepone al indexar (`LegalChunk.embedding_text`) y nunca se guarda en `text`.

**Fórmulas publicadas como imagen (auditoría de la Fase 1, decisión del usuario):** 9 párrafos del BOE son
imágenes sin texto. En su lugar se inserta el marcador literal `[Fórmula publicada como imagen: consultar el texto
oficial en el BOE]`, única excepción documentada a la regla de texto literal, para que el LLM no rellene la fórmula
de memoria. Los `unit_id` afectados quedan en `ingest_summary.json`, y el dataset dorado incluye un caso trampa.

**Considerandos:** se parsean y guardan (`UnitType.CONSIDERANDO`) pero **no se indexan en v1**: no son
vinculantes y diluyen el ranking. Indexarlos es una variante candidata para el ablation (Fase 4+).

**Reproducibilidad del LLM gratuito:** las respuestas del LLM se cachean en disco con clave
`sha256(modelo + prompt + esquema)` para que la evaluación sea repetible y no consuma cuota.

**Portabilidad de Structured Outputs (P1-5):** el esquema enviado al LLM se genera con
`strict_json_schema()`, que lo aplana sin `$defs`/`$ref`, pone `additionalProperties: false` y marca
todas las propiedades como `required`. Si un proveedor de fallback no soporta JSON Schema, se degrada a
*JSON mode* y se valida con Pydantic. Si la validación falla, hay 1 reintento y después abstención
`provider_error`.

**Presupuesto de latencia en CPU (P1-5):** el reranker (568 M parámetros) sobre 20 candidatos en las 2 vCPU
de HF Spaces puede superar los 10 s. Plan, por orden, y cada paso se mide antes de aplicar el siguiente:
(1) truncar los pares a 512 tokens y procesarlos por lotes; (2) exportar el reranker a ONNX INT8
(`optimum` + `onnxruntime`, coste 0 €); (3) reducir `top_k_candidates` de 20 a 10, solo si el ablation
muestra que no se pierde Recall@5. Objetivo: P95 extremo a extremo ≤ 8 s en HF Spaces. Si no se alcanza,
se documenta como limitación.

**Qdrant Cloud Free (P1-5):** el free tier suspende los clústeres inactivos. El índice se reconstruye
siempre de forma determinista desde `data/processed/chunks.jsonl` con un único comando (Fase 2), y
`GET /api/health` informa de `qdrant_ok` y `collection_points` para detectar un clúster vacío o suspendido.

**Fuente de los textos UE (Fase 1, decisión del usuario):** eur-lex.europa.eu responde a las descargas
automáticas con un reto AWS WAF, que no se evade. Los textos se obtienen de **Cellar**, el repositorio
abierto oficial de la Oficina de Publicaciones (`publications.europa.eu/resource/celex/{CELEX}`). La última
versión consolidada se localiza con su endpoint SPARQL oficial; si no existe o no se puede descargar, se usa
el original de Cellar con aviso en el manifest. Coste 0 €.

## Alternativas descartadas
- **`Qwen3-Embedding-0.6B` + FastEmbed BM25:** dos modelos y dos pipelines; BM25 sin stemming español
  rinde peor en texto jurídico flexionado. Se mantiene como plan B si bge-m3 resulta lento en CPU.
- **pgvector / Chroma:** sin búsqueda híbrida con RRF nativa ni free tier gestionado equivalente.
- **Reranking con LLM:** no determinista, consume cuota gratuita y añade latencia.
- **OpenAI / Anthropic / Cohere de pago:** violan el invariante de coste 0 €.
- **Corpus en inglés:** las circulares del BdE solo existen en español; mezclar idiomas en un mismo
  índice degrada el canal disperso y complica la evaluación.

## Consecuencias
- (+) Un solo modelo de embeddings para denso y disperso simplifica el ablation (mismo tokenizer).
- (+) Todo el retrieval es local y determinista; solo la generación depende de un servicio externo.
- (−) bge-m3 + reranker en CPU de HF Spaces: latencia esperada P95 de varios segundos. Se medirá en
  Fase 4 y se documentará como limitación.
- (−) Los free tiers tienen límites de peticiones (RPM/RPD) que pueden cambiar sin aviso → caché,
  fallback y reintentos con backoff son obligatorios (Fase 3).
- (−) **[Superado en la Fase 1]** La Circular 4/2017 se sustituyó por la 5/2012 porque el BOE no ofrece texto
  consolidado de la 4/2017 (indexarla supondría citar redacciones modificadas). Texto original de esta nota:
  la Circular 4/2017 es muy extensa y su parte técnica son plantillas: se excluyen los anexos, lo
  que limita las preguntas sobre estados financieros concretos (limitación documentada).

## Revisión de la Fase 2 (2026-12-01): indexación y retrieval
Detalle y motivos en `docs/phases/FASE_2_PLAN_TICKETS.md` (D1–D10) y `docs/phases/FASE_2_ENTREGABLE.md`.

- **RRF nativo con k = 60** (`RrfQuery(rrf=Rrf(k=60))`, Qdrant ≥ v1.17; imagen fijada `qdrant/qdrant:v1.20.2`,
  `qdrant-client==1.20.0`). Qdrant usa k = 2 por defecto. `rrf_k` es configurable para el ablation.
- **Traza por rama:** una sola `query_batch_points` con rama densa, rama dispersa y consulta fusionada, todas con búsqueda
  exacta (`exact=True`, < 5 ms sobre ~1.500 puntos). Si la consulta no tiene términos dispersos: búsqueda densa y RRF
  calculado en Python.
- **Implementación de los modelos:** `FlagEmbedding` (`BGEM3FlagModel`, `FlagReranker` con `normalize=True`) en **fp32** por
  defecto. Plan B cerrado si dejara de instalarse: wrapper propio con `transformers` o `sentence-transformers`.
- **Subconjunto indexado:** artículos, normas, anexos UE y disposiciones BdE (1.523 chunks). Los considerandos se excluyen
  (`exclude_unit_types`, preparado para una variante de ablation que los incluya).
- **Colecciones versionadas** `finrag_chunks_{sha12}_{slug}_{subset}_{ts}` + alias `finrag_chunks` con cambio atómico
  (*blue-green*). Poda y `rollback` por familia (modelo + subconjunto).
- **Caché de embeddings** `.npz` (sin pickle) con clave = sha del corpus + modelo + precisión + longitud máxima + subconjunto.
- **Reranker:** puntúa `embedding_text` con `max_length = 640` (elimina el truncado medido con 512 sin coste de latencia
  apreciable). **Riesgo abierto:** ~57 s de p50 por consulta en CPU con 2 hilos en la máquina de desarrollo; se decide en la
  Fase 3 con ADR propio (ONNX INT8, menos candidatos, reranker más pequeño o limitación documentada).
- **τ:** sin valor provisional; `hybrid_rerank` exige τ explícito hasta la calibración de la Fase 4 (ADR-003).
- **Entorno de modelos solo en Linux (D10):** `torch` (índice `pytorch-cpu`) y `FlagEmbedding` con marcador
  `sys_platform == 'linux'`. Los modelos se ejecutan en el contenedor `ml` (Linux CPU, igual que HF Spaces) porque el Mac de
  desarrollo es Intel y torch ya no publica versiones para macOS Intel. Los tests por defecto usan dobles y corren en
  cualquier plataforma. El presupuesto de latencia se mide en ese contenedor con 2 hilos.

## Revisión de la Fase 3 (2026-12-02): cadena de proveedores LLM
Decisión del usuario con los datos del humo real extremo a extremo de T3.7 (`backend/tests/generation/test_e2e_real.py`).

- **Orden por defecto: Groq → Gemini → OpenRouter** (`PROVIDER_ORDER`), en lugar de Gemini primero.
  - **Groq** (`openai/gpt-oss-20b`, `json_schema` con `strict: true`) respondió en unos 1,2 s, con citas verificadas.
  - **Gemini 3.8 Flash Free** devolvió 503 y 504 en todas las llamadas de la prueba; un 504 tardó 18,5 s.
  
  El orden es configuración, así que se puede devolver Gemini a la cabeza sin tocar código si su cuota gratuita se estabiliza.
- **Timeout por llamada: 10 s** (antes 20 s), para que un proveedor caído no consuma el SLO de ADR-004 §7 antes del fallback.
- **Clientes:** SDK oficiales `google-genai` (Gemini, API nativa) y `openai` (Groq y OpenRouter), con los reintentos
  internos desactivados (D1 del plan de la Fase 3).
