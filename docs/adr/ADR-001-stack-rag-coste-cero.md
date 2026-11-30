# ADR-001 — Stack RAG de coste 0 €

- **Estado:** Aceptado (Fase 0, 2026-11-30) · pendiente de auditoría Gemini 4 Neon
- **Decisores:** Usuario (corpus, idioma, split τ) · Opus 5.5 (Orquestador)

## Contexto
FinRAG debe responder preguntas de cumplimiento normativo bancario con citas verificables, coste
estrictamente 0 € y sin tarjeta de crédito (AGENTS.md §1.1). El corpus son 10 textos oficiales en
español (`docs/corpus/catalog.yaml`). El sistema se ejecuta en un portátil (CPU/MPS) y se despliega en
Hugging Face Spaces (CPU, Docker gratuito) con Qdrant Cloud Free (1 GB).

## Decisión

| Componente | Elección | Detalle |
| :--- | :--- | :--- |
| Corpus | 7 textos UE (EUR-Lex HTML) + 3 Circulares BdE (BOE XML) | AI Act, DORA, MiCA, RTS DORA 2024/1772, 2024/1773, 2024/1774, RTS MiCA 2025/305, CBE 2/2016, 4/2017 (solo cuerpo de Normas, sin anexos/plantillas) y 1/2026 |
| Idioma | Español (versión oficial ES) | Corpus, preguntas del dataset dorado y respuestas en ES |
| Chunking | Por unidad estructural (artículo UE / "Norma" BdE) | Sub-chunk en límites de apartado si supera **400 tokens** (tokenizer de bge-m3); cada sub-chunk conserva `article_id` padre y jerarquía completa (`LegalChunk`) |
| Embeddings | `BAAI/bge-m3` (local) | Un único modelo produce vector **denso (1024, coseno)** y **disperso** (pesos léxicos aprendidos); multilingüe y con buen rendimiento en ES |
| Vector DB | Qdrant (Docker local / Cloud Free 1 GB) | Colección con vectores con nombre `dense` + `sparse`; Query API con `prefetch` (top-20 por rama) + fusión **RRF**; índices de payload en `norma`, `article_id`, `unit_type` |
| Reranker | `BAAI/bge-reranker-v2-m3` (local) | Cross-encoder sobre top-20 → top-5; puntuación normalizada con sigmoide a [0,1] para compararla con τ; interfaz `Reranker` intercambiable |
| LLM | Gemini 3.8 Flash (Google AI Studio, free tier) | `temperature=0`, Structured Outputs con el esquema `LLMStructuredAnswer` |
| Fallback LLM | Groq (free tier) → OpenRouter `:free` | Mismo contrato de salida; interfaz `LLMProvider` con cadena de fallback |
| Observabilidad | Arize Phoenix (local, OSS) | Trazas OpenTelemetry por etapa (embed, search, rerank, LLM, verify) |
| Backend | Python 3.12+, `uv`, FastAPI, Pydantic v2, `ruff`, `pytest` | Contratos en `backend/src/finrag/contracts/` |

**Estimación de tamaño:** ~10 docs → del orden de 3–8 k chunks × (1024 × 4 B denso + disperso) ≈
20–60 MB. Cabe holgadamente en el free tier de Qdrant Cloud (1 GB).

**Considerandos:** se parsean y guardan (`UnitType.CONSIDERANDO`) pero **no se indexan en v1**: no son
vinculantes y diluyen el ranking. Indexarlos es una variante candidata para el ablation (Fase 4+).

**Reproducibilidad del LLM gratuito:** las respuestas del LLM se cachean en disco con clave
`sha256(modelo + prompt + esquema)` para que la evaluación sea repetible y no consuma cuota.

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
- (−) La Circular 4/2017 es muy extensa y su parte técnica son plantillas: se excluyen los anexos, lo
  que limita las preguntas sobre estados financieros concretos (limitación documentada).
