# Backend de FinRAG
Paquete Python 3.12+ `finrag` (FastAPI, Pydantic v2, Qdrant, reranker), gestionado con `uv`.
Ejecuta `make install` para instalar y `make check` para lint y tests.

## Ingesta del corpus

Pipeline reproducible de los 10 documentos oficiales del catálogo (`docs/corpus/catalog.yaml`):
descarga verificada → parseo estructural (EUR-Lex/Cellar y BOE) → chunking por artículo (≤ 400 tokens).
Coste 0 €. Desde la raíz del repositorio:

| Comando | Qué hace | Red |
| :--- | :--- | :---: |
| `make ingest` (= `uv run python -m finrag.ingest all`) | `download` + `parse` | Sí |
| `make ingest-download` (= `... download [--force] [--update-lock]`) | Descarga, verifica identificadores y sha256 contra el lock | Sí |
| `make ingest-parse` (= `... parse`) | Parsea `data/raw/` ya verificado y genera las salidas | No (tokenizer en caché) |

**Salidas** (no versionadas, salvo `STATS.md`):

- `data/processed/chunks.jsonl`: un `LegalChunk` por línea, orden estable (catálogo → `source_order` → `sub_chunk_index`). Incluye considerandos.
- `data/processed/skipped.jsonl`: `{doc_id, unit_id, reason}` por cada unidad excluida (derogadas, anexos).
- `data/processed/ingest_summary.json`: unidades y chunks por documento y `sha256` de `chunks.jsonl`.
- `docs/corpus/STATS.md`: estadísticas por norma (unidades por tipo, chunks, tokens p50/p95/max, % sub-chunkeadas, excluidas y motivos), totales y versión de cada documento.

**Determinismo:** dos ejecuciones de `parse` producen `chunks.jsonl` byte a byte idéntico (mismo `sha256`).
`parse` no descarga nada: si `data/raw/` falta o no coincide con `docs/corpus/manifest.lock.json`, falla con un
mensaje que sugiere `download`.

**Tiempos aproximados** (medidos en el equipo de desarrollo; dependen de la red):

- `download`: del orden de 1–2 min (espera de 1 s entre peticiones para no saturar Cellar/BOE).
- `parse`: ~12 s con el tokenizer de `BAAI/bge-m3` en caché (solo `tokenizer.json`; la primera vez se descarga una vez).

**Tests de integridad** (sobre el corpus real, se saltan si no existe `data/processed/chunks.jsonl`):

```bash
uv run pytest -m corpus -o addopts="-q --strict-markers"
```

La CLI completa tiene tests offline en `backend/tests/ingest/test_cli.py` (corpus mínimo de fixtures, contador de tokens falso).

## Indexación y búsqueda (Fase 2)

Búsqueda híbrida (denso + disperso con RRF, k = 60) sobre Qdrant, seguida de un reranker `bge-reranker-v2-m3`.

### Requisitos

- **Docker Desktop** con unos **8 GB de RAM** asignados (el contenedor `ml` usa ~4,5 GB de RSS con el reranker cargado).
- **Por qué los modelos corren en Docker (D10):** `torch` ya no publica versiones para macOS Intel, que es la máquina de
  desarrollo. Por eso `torch` y `FlagEmbedding` se instalan solo en Linux (`sys_platform == 'linux'`) y los modelos se
  ejecutan en el contenedor `ml` (Linux CPU). Es el mismo entorno que usará Hugging Face Spaces.
- **`make check` funciona en el Mac sin Docker:** la suite por defecto usa dobles falsos y `QdrantClient(":memory:")`, sin
  red, pesos ni servidor.

### Primera indexación

Desde la raíz del repositorio, con `data/processed/chunks.jsonl` generado (ver «Ingesta del corpus»):

| Paso | Comando | Qué hace |
| :--- | :--- | :--- |
| 1 | `make qdrant-up` | Levanta Qdrant v1.20.2 (`docker compose up -d qdrant`, puertos 6333 y 6334). |
| 2 | `make ml-build` | Construye la imagen `ml` (`docker/ml.Dockerfile`): Python 3.12, torch CPU y FlagEmbedding. |
| 3 | `make index` | Calcula embeddings de `bge-m3` (denso y disperso), crea la colección versionada, la carga en Qdrant y mueve el alias. |

La **primera indexación tarda unos 43 minutos** en CPU (máquina de desarrollo, 4 núcleos, fp32). Las siguientes
**reutilizan la caché de embeddings** de `data/processed/embeddings/` (`.npz`, ignorada por Git), así que reconstruir
la colección tarda mucho menos.

Qué se indexa: 1.523 puntos (1.688 chunks menos los 165 considerandos, excluidos por diseño, D4).

### Consultas

Dentro del contenedor, en los tres modos del Ablation Study:

```bash
# Denso solo (sin reranker)
docker compose run --rm ml uv run python -m finrag.retrieval search "¿Qué exige el art. 19 de DORA?" --mode dense

# Híbrido denso + disperso con RRF
docker compose run --rm ml uv run python -m finrag.retrieval search "¿Qué exige el art. 19 de DORA?" --mode hybrid

# Híbrido + reranker (exige τ explícito, ver nota)
docker compose run --rm ml uv run python -m finrag.retrieval search "¿Qué exige el art. 19 de DORA?" --mode hybrid_rerank --tau 0.0
```

Filtros y salida:

- `--norma` (repetible): filtra por norma, por ejemplo `--norma DORA --norma MICA`. Valores válidos: `AI_ACT`, `DORA`,
  `MICA`, `DORA_RTS_ICT_RISK`, `DORA_RTS_INCIDENTS`, `DORA_RTS_ICT_CONTRACTS`, `MICA_RTS_CASP_AUTH`,
  `BDE_CIRCULAR_2_2016`, `BDE_CIRCULAR_5_2012`, `BDE_CIRCULAR_1_2026`.
- `--articulo`: filtra por artículo, por ejemplo `--articulo 19` (acepta formatos como «Art. 19» o «19.4», que se normalizan).
  Los anexos y disposiciones no tienen artículo, así que este filtro no los devuelve.
- `--json`: salida JSON del `RetrievalTrace` (puntuaciones denso, disperso, RRF y reranker por cada resultado).

> **τ en `hybrid_rerank`:** el modo exige `--tau` (o la variable `RERANK_TAU`) de forma explícita. El umbral **no se
> calibra en la Fase 2** (D9): se calibrará en la Fase 4 con el split `calibration` del dataset dorado. Un valor provisional
> sería *data leakage*. `--tau 0.0` aquí solo sirve para inspeccionar la traza.

### Colecciones versionadas y alias *blue-green*

- Cada colección se llama `finrag_chunks_{sha12}_{modelo}_{subconjunto}_{timestamp}`: `sha12` es el hash del corpus,
  `modelo` el embedder (`bge-m3`), `subconjunto` los tipos de unidad indexados y `timestamp` el momento de creación.
- El alias `finrag_chunks` apunta siempre a la colección activa. El cambio de alias es atómico. Nunca se escribe en la
  colección activa.
- **Reutilización:** si el alias ya apunta a una colección con el mismo prefijo y el mismo número de puntos, `make index`
  no hace nada y devuelve `reused: true`.
- **`--force`:** crea una colección nueva aunque la actual sea válida (p. ej. tras cambiar el corpus). Usa la caché de
  embeddings, así que no recalcula el modelo.
- **Poda (`keep_previous = 1`):** tras mover el alias se eliminan las colecciones inactivas de la misma familia, dejando
  solo la anterior. Así Qdrant Cloud Free no se llena.
- **`rollback`:** devuelve el alias a la colección anterior de la **misma familia** (mismo modelo y subconjunto):

```bash
docker compose run --rm ml uv run python -m finrag.retrieval rollback
```

### Qdrant Cloud Free

1. Pon `QDRANT_URL` (`https://<tu-clúster>:6333`) y `QDRANT_API_KEY` en `.env` (si tenías `QDRANT_URL=http://localhost:6333` en un `.env` previo para local, coméntala o sustitúyela por la de Cloud). Nunca subas `.env` a Git.
2. **Comprueba la versión:** el clúster debe correr Qdrant **≥ v1.17** (la fusión RRF con `Rrf(k)` no existe antes). Con la
   clave, `curl -s -H "api-key: $QDRANT_API_KEY" "$QDRANT_URL/"` devuelve `"version"` en la respuesta.
3. Indexa sin levantar el Qdrant local (`--no-deps`; `docker-compose.yml` respeta `QDRANT_URL` y `QDRANT_API_KEY` desde `.env`):

```bash
make index-cloud
```

Como la caché de embeddings ya existe, el paso reutiliza los vectores y solo sube los puntos. **Pendiente de verificación manual** con un clúster real.

### Tests

| Comando | Qué ejecuta | Requisitos |
| :--- | :--- | :--- |
| `make check` | Lint y suite por defecto (sin red, pesos ni servidor). | Mac, sin Docker |
| `make test-models` | Tests `models` sin corpus (embedder y reranker reales) dentro del contenedor. | `make ml-build` |
| `make test-smoke` | Humo real sobre el corpus: 8 consultas, 3 modos, criterio ≥ 7/8. | Contenedor y `chunks.jsonl`; el índice no hace falta |
| `uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"` | Test contra Qdrant real (valida `Rrf(k)` en el servidor). | `make qdrant-up` |

### Benchmark de latencias

```bash
docker compose run --rm ml uv run python -m finrag.retrieval bench --device cpu --threads 2 --repeat 3 --rerank-max-length 640 --json
```

Mide p50/p95 por etapa (embed, búsqueda, reranker, total) y el RSS pico. Opciones: `--threads`, `--repeat`,
`--rerank-max-length` (512 o 640), `--tau` y `--queries`.

> **Riesgo abierto para la Fase 3:** en la máquina de desarrollo (CPU, 2 hilos) el **reranker tarda unos 57 s de p50**,
> y supone más del 98 % del tiempo de consulta. Frente a un presupuesto de latencia de 8 s, no basta con ONNX INT8.
> Las opciones (menos candidatos, reranker más pequeño, pasajes más cortos o aceptar la limitación) se decidirán con
> un ADR al empezar la Fase 3, midiendo antes en hardware equivalente al de Hugging Face Spaces.
> Detalle en `docs/phases/FASE_2_ENTREGABLE.md`, §6.

## Generación (Fase 3)

Generación con `temperature=0`, JSON estricto (`LLMStructuredAnswer`: `status` + `claims`), verificación determinista de citas y abstención en doble capa (pre-LLM con `τ` y post-LLM con `verify`).

### Comando `ask`

Desde la raíz del repositorio (en el contenedor `ml`, con Qdrant levantado y claves en `.env`):

```bash
# Atajo con Makefile (TAU=0.1 por defecto, provisional y NO calibrado)
make ask Q="¿Qué exige el art. 19 de DORA?" TAU=0.1

# Invocación directa con opciones completas
docker compose run --rm ml uv run python -m finrag.generation ask \
  "¿Qué exige el art. 19 de DORA?" \
  --tau 0.1 \
  --mode hybrid_rerank \
  --norma DORA \
  --json \
  --no-cache
```

Opciones principales:

- `--tau <τ>`: umbral del gate de reranker en `[0, 1]`. **Obligatorio en `hybrid_rerank` (D5)**; en `dense` e `hybrid` no se usa.
- `--mode`: `dense`, `hybrid` o `hybrid_rerank` (por defecto).
- `--norma` (repetible) y `--articulo`: filtros de recuperación.
- `--json`: vuelca el `FinRAGResponse` completo por `stdout` (el aviso de `τ` no calibrado va a `stderr`).
- `--no-cache`: desactiva la caché en disco aunque `LLM_CACHE_DIR` esté definida.

> **`τ` no calibrado (D5):** `0.1` es un valor provisional solo para pruebas de humo y cableado. La calibración empírica de `τ` se realiza en la Fase 4 sobre el split `calibration` del dataset dorado.

### Cadena de proveedores y caché

- **Cadena de fallback (D1, D3):** `gemini` (`google-genai`) → `groq` (`openai` compatible) → `openrouter` (`openai` compatible `:free`).
  - Errores de transporte, `429`, timeouts, `5xx` o `4xx` no reintentables pasan directamente al siguiente proveedor sin reintentos internos.
  - Si un proveedor devuelve JSON que no valida contra `LLMStructuredAnswer`, se realiza **1 único reintento** en el mismo proveedor con un turno de corrección (errores de Pydantic, sin reinyectar la salida inválida); si vuelve a fallar, pasa al siguiente proveedor.
  - Si todos fallan, el motor devuelve abstención con `abstention_reason="provider_error"` sin lanzar excepciones.
- **Caché en disco (D7):** `data/cache/llm/{sha256}.json` (escritura atómica, sin `pickle`). Está desactivada por defecto en `GenerationSettings` (`LLM_CACHE_DIR` vacío), y el CLI la activa en `data/cache/llm` salvo `--no-cache`. Solo cachea respuestas `LLMStructuredAnswer` válidas (tanto `answered` como `abstained`).

### Variables de entorno

Configúralas en `.env` (nunca subas `.env` ni valores de claves a Git):

- Claves (opcionales individualmente; los proveedores sin clave se omiten): `GEMINI_API_KEY` (o `GOOGLE_API_KEY`), `GROQ_API_KEY`, `OPENROUTER_API_KEY`.
- Modelos y orden: `LLM_PRIMARY`, `GROQ_MODEL`, `OPENROUTER_MODEL`, `PROVIDER_ORDER`.
- Modos de esquema (D2): `GEMINI_SCHEMA_MODE`, `GROQ_SCHEMA_MODE`, `OPENROUTER_SCHEMA_MODE` (`json_schema_strict`, `json_schema_stripped`, `json_object`).
- Límites y caché: `LLM_TIMEOUT_S` (20.0 s), `LLM_MAX_OUTPUT_TOKENS` (1024), `LLM_CACHE_DIR`, `RERANK_TAU`.

### Humo extremo a extremo

```bash
docker compose run --rm ml uv run pytest backend/tests/generation/test_e2e_real.py \
  -m "network and models and corpus and qdrant" -o addopts="-q --strict-markers -s"
```

Si no hay claves LLM en `.env`, el test se salta limpiamente (`pytest.skip`).
