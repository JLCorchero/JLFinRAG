# Fase 2 — Plan de tickets: Búsqueda Híbrida (Qdrant) + Reranker

> **Estado:** revisión 3 (2026-12-01). D1–D4 validadas por el usuario. Pre-auditoría de Gemini 4 Neon `BLOQUEADO`
> (3 P0, 6 P1, 3 P2) → revisión 2 → reauditoría `APROBADO CON CONDICIONES` (0 P0, 4 P1, 3 P2) → condiciones integradas
> en esta revisión 3 (ver §"Trazabilidad"). **Rev. 3.1:** D10 (Mac Intel → modelos en Docker Linux) tras el primer intento de T2.1.
> **Equipo:** Implementador `DeepSeek V4 Pro` (OpenCode) · Repetitivas `Haiku 5.5` (Claude Code) · Auditoría `Gemini 4 Neon` (Antigravity).
> **Reglas comunes a todos los tickets:** leer `AGENTS.md` y `MEMORY.md`; todo en español salvo identificadores;
> no modificar `backend/src/finrag/contracts/` salvo donde el ticket lo autoriza explícitamente; `ruff check`,
> `ruff format --check` y `pytest` en verde; **los tests por defecto no usan red, ni pesos de modelos, ni un servidor
> Qdrant** (usan `QdrantClient(":memory:")` y los dobles `FakeEmbedder`/`FakeReranker`); sin dependencias de pago; sin
> commits (integra el Orquestador). **Antes de escribir código contra `qdrant-client` o `FlagEmbedding`, consulta su
> documentación actual con Context7** y, si la API difiere de este plan, avisa al Orquestador en lugar de improvisar.

**Objetivo:** dado `data/processed/chunks.jsonl` (Fase 1), construir un índice Qdrant reproducible y un `Retriever` que
devuelva un `RetrievalTrace` válido en los tres modos del Ablation Study (`dense`, `hybrid`, `hybrid_rerank`).

## Decisiones de diseño

| # | Decisión | Motivo | Estado |
| :--- | :--- | :--- | :--- |
| D1 | **RRF nativo de Qdrant con `k=60`**, fijado explícitamente (`RrfQuery(rrf=Rrf(k=60))`, requiere Qdrant ≥ v1.17) | Qdrant usa `k=2` por defecto, que premia mucho el primer puesto de cada rama; `k=60` es el estándar (Cormack et al., 2009). Configurable para el ablation | Validada |
| D2 | **Traza por rama con una sola `query_batch_points`**: densa + dispersa + fusionada RRF, con **búsqueda exacta** (`SearchParams(exact=True)`) en ramas y prefetches. En `dense`, una sola petición | La fusión nativa no devuelve las puntuaciones por rama y el Inspector las necesita. `exact=True` sobre ~1.523 puntos cuesta < 5 ms, elimina el ruido HNSW y garantiza que ramas y prefetches coinciden | Validada (+ exact) |
| D3 | **`FlagEmbedding`** para `bge-m3` (`BGEM3FlagModel`) y el reranker (`FlagReranker`, sigmoide), en **fp32 por defecto** en todos los dispositivos | Implementación de referencia de los modelos de ADR-001. fp32 evita desalinear la caché del corpus (Mac) con las consultas y τ (CPU de HF Spaces). **Plan B cerrado:** si la instalación falla, se para y el Orquestador decide entre un wrapper propio (`transformers` + `sparse_linear.pt`) y `sentence-transformers` `CrossEncoder` | Validada |
| D4 | Se indexan artículos, normas, anexos UE y disposiciones BdE (**1.523 chunks**). Se excluyen los 165 considerandos (parámetro `exclude_unit_types`). Los anejos-plantilla de las Circulares ya se excluyeron en la Fase 1 | ADR-001 excluye los considerandos en v1; los anexos del AI Act y MiCA y las disposiciones BdE son vinculantes | Validada |
| D5 | Colecciones versionadas `finrag_chunks_{sha12}_{slug}_{YYYYMMDDTHHMMSSZ}` + alias `finrag_chunks` con cambio atómico (*blue-green*). Nunca se escribe en la colección activa | Condición de la auditoría de la Fase 1; el sufijo temporal permite ordenar para el rollback y reindexar con `--force` | Acordada |
| D6 | Normalización del filtro `articulo` en el contrato `QueryFilters` | P2-3 de la auditoría de la Fase 1 | Acordada |
| D7 | El reranker puntúa `chunk.embedding_text` (cabecera + texto literal). `rerank_max_length=512` provisional: T2.8 mide cuántos pares lo superan y el coste de subir a 640 | La cabecera da contexto a sub-chunks ambiguos. Decidir el límite con datos, no a ciegas | Orquestador |
| D8 | Caché en disco de los embeddings del corpus (`data/processed/embeddings/{clave}.npz`, ignorada por Git) | Reconstruir en Qdrant Cloud Free sin recalcular embeddings | Orquestador |
| D10 | **Modelos solo en Linux (Docker).** La máquina de desarrollo es un Mac Intel (x86_64, sin MPS) y torch ya no publica versiones para macOS Intel. `torch` y `FlagEmbedding` se declaran con marcador `sys_platform == 'linux'`; en el Mac, `make check` sigue nativo con los dobles falsos, e indexación, tests `models` y `bench` se ejecutan en un contenedor Linux CPU (`ml`) | Decisión del usuario (2026-12-01). Bonus: el entorno de modelos es el mismo que HF Spaces (Linux x86_64 CPU) | Validada |
| D9 | τ **no** se calibra en la Fase 2: `hybrid_rerank` exige τ explícito (argumento o `RERANK_TAU`) | La calibración es de la Fase 4 con el split `calibration` (ADR-003); un τ provisional sería *data leakage* | Acordada |

## Estructura de archivos

```
backend/src/finrag/retrieval/
  __init__.py          exporta Retriever, RetrievalSettings, build_index
  __main__.py          CLI: index | rollback | search | bench               (T2.4, T2.7, T2.8)
  config.py            RetrievalSettings (pydantic-settings)                (T2.2)
  filters.py           build_qdrant_filter(QueryFilters)                    (T2.2)
  embedder.py          Embedder (Protocol), EmbeddedText, BgeM3Embedder     (T2.3)
  embedding_cache.py   save/load de embeddings del corpus (.npz)            (T2.3)
  indexer.py           colecciones versionadas, alias, build_index, rollback (T2.4)
  search.py            HybridSearcher: etapa 1 (dense / hybrid RRF)         (T2.5)
  reranker.py          Reranker (Protocol), BgeReranker                     (T2.6)
  pipeline.py          Retriever.retrieve → RetrievalTrace                  (T2.7)
backend/src/finrag/contracts/retrieval.py   normalize_articulo + validador  (T2.2, autorizado)
backend/tests/retrieval/
  fakes.py             FakeEmbedder, FakeReranker (deterministas)           (T2.3, T2.6)
  smoke_queries.yaml   8 consultas de humo (lo commitea el Orquestador antes de despachar T2.8)
  test_*.py
docker-compose.yml     Qdrant local con versión fijada                      (T2.1)
```

## Grafo de dependencias
```
T2.1 (infra) ──► T2.2 (config + filtros) ──► T2.3 (embedder + caché) ──► T2.4 (indexer) ──► T2.5 (búsqueda etapa 1) ─┐
                                        └──► T2.6 (reranker) ──────────────────────────────────────────────────────┼──► T2.7 (Retriever + traza) ──► T2.8 (humo real + latencias) ──► T2.9 (docs)
```
T2.6 se puede hacer en paralelo con T2.3–T2.5.

---

### T2.1 — Infraestructura: Qdrant local, dependencias y marcadores · `Haiku 5.5`
**Alcance:** `docker-compose.yml`, `pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`.
**Criterios de aceptación:**
- `docker-compose.yml` con un único servicio `qdrant`: imagen `qdrant/qdrant:vX.Y.Z` fijada a la **última estable ≥ v1.17.0**
  (confírmalo con Context7 y las notas de versión), puertos `6333:6333` y `6334:6334`, volumen `./qdrant_storage:/qdrant/storage`.
- Dependencias: `qdrant-client==1.20.0` (imagen `qdrant/qdrant:v1.20.2`, ya verificadas en el primer intento), `numpy`,
  `pydantic-settings`, y **solo en Linux** (D10): `"torch; sys_platform == 'linux'"` como dependencia **directa** (sin ello
  `[tool.uv.sources]` no se aplica y el lock arrastra 43 paquetes `nvidia-*`) y `"FlagEmbedding; sys_platform == 'linux'"`.
  En el Mac, `uv sync --all-groups` no instala ni torch ni FlagEmbedding.
- **`torch` solo-CPU en Linux:** en `pyproject.toml`, índice `pytorch-cpu` (`https://download.pytorch.org/whl/cpu`,
  `explicit = true`) y `[tool.uv.sources] torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]`; en macOS,
  PyPI. Comprueba con `uv lock` que en Linux no aparecen paquetes `nvidia-*`. Si alguna dependencia transitiva
  arrastra `torchvision` o `torchaudio`, decláralas también en `[tool.uv.sources]` con el índice `pytorch-cpu`.
- **Contingencia cerrada:** si `uv add FlagEmbedding` falla o obliga a bajar `huggingface-hub` (<2.5) o `tokenizers` (<0.23.3),
  **no fuerces versiones ni cambies de librería**: deja el repo como estaba e informa del error exacto de resolución.
- Marcadores nuevos: `models` (cargan pesos de Hugging Face) y `qdrant` (servidor Qdrant real). `addopts` pasa a
  `-m "not network and not models and not qdrant"`.
- **Contenedor de modelos `ml`** (D10): `docker/ml.Dockerfile` (base `python:3.12-slim`, `uv` copiado desde la imagen oficial
  `ghcr.io/astral-sh/uv`, `uv sync --frozen --all-groups` con la caché de uv en un volumen) y servicio `ml` en `docker-compose.yml`
  que monta el repo en `/app`, un volumen `hf_cache` en `/root/.cache/huggingface`, `QDRANT_URL=http://qdrant:6333`, `env_file: .env`
  (opcional, `required: false`) y `depends_on: qdrant`. Sin GPU.
- `Makefile`: `qdrant-up`, `qdrant-down`, `ml-build` (`docker compose build ml`), `index`
  (`docker compose run --rm ml uv run python -m finrag.retrieval index`) y `test-models`
  (`docker compose run --rm ml uv run pytest -m "models" -o addopts="-q --strict-markers"`). Añádelos a `.PHONY`.
- `.env.example`: `QDRANT_COLLECTION_ALIAS=finrag_chunks`, `QDRANT_TIMEOUT_S=60`, `RRF_K=60`, `EMBED_DEVICE=auto`,
  `USE_FP16=false` (con comentario en español). `.gitignore` ya cubre `data/processed/*`: comprueba que incluye `embeddings/`.
- **Humo de RRF en modo local** (`backend/tests/retrieval/test_qdrant_local_rrf.py`, sin marcadores): en `QdrantClient(":memory:")`
  con 6 puntos y dos ramas cuyos órdenes difieren, `RrfQuery(rrf=Rrf(k=60))` y `Rrf(k=2)` producen órdenes distintos y el de
  `k=60` coincide con `qdrant_client.hybrid.fusion.reciprocal_rank_fusion(..., ranking_constant_k=60)`. Si el modo local
  ignora `k`, el test lo debe evidenciar (no lo marques `skip`): informa al Orquestador.
**Tests obligatorios:** el humo anterior + `make check` en verde en el Mac. Verificación manual: `make qdrant-up`,
  `curl -s localhost:6333/healthz`, `make ml-build` y `docker compose run --rm ml uv run python -c "import torch, FlagEmbedding; print(torch.__version__)"`
  (debe mostrar una versión `+cpu`).
- Nota de API (verificada en el primer intento): en `query_points` el argumento es `search_params=`; en `Prefetch` y `QueryRequest`, `params=`.

### T2.2 — Configuración, normalización de `articulo` y filtros Qdrant · `DeepSeek V4 Pro`
**Alcance:** `retrieval/config.py`, `retrieval/filters.py` y **cambio autorizado** en `contracts/retrieval.py`.
**Interfaces producidas:**
- `RetrievalSettings(BaseSettings)` (lee `.env`, sin prefijo): `qdrant_url: str = "http://localhost:6333"`,
  `qdrant_api_key: str | None = None`, `qdrant_timeout_s: float = 60.0`, `qdrant_collection_alias: str = "finrag_chunks"`,
  `embedding_model: str = "BAAI/bge-m3"`, `reranker_model: str = "BAAI/bge-reranker-v2-m3"`,
  `embed_device: Literal["auto","cpu","mps","cuda"] = "auto"`, `use_fp16: bool = False`, `top_k_candidates: int = 20`,
  `top_k_final: int = 5`, `rrf_k: int = 60`, `rerank_max_length: int = 512`, `rerank_batch_size: int = 8`,
  `embed_batch_size: int = 8`, `rerank_tau: float | None = None` (en `[0, 1]`).
  Validaciones: `1 <= top_k_final <= top_k_candidates <= 99` (los `citation_id` van de `C1` a `C99`); `rrf_k >= 1`; las cadenas
  vacías de `QDRANT_API_KEY` y `RERANK_TAU` se tratan como `None`.
- `normalize_articulo(raw: str) -> str` en `contracts/retrieval.py` y `field_validator("articulo", mode="after")` en `QueryFilters`
  que la aplica tras el `strip`/no-vacío actual (`""` y `"   "` **siguen** dando `ValidationError`; no rompas
  `test_retrieval_strings_reject_blank`).
- `build_qdrant_filter(filters: QueryFilters) -> models.Filter | None`: `normas` → `MatchAny` sobre `norma`; `articulo` →
  `MatchValue` sobre `articulo`; sin filtros → `None`. Docstring: anexos y disposiciones tienen `articulo=None`, así que el
  filtro por artículo solo devuelve unidades `articulo`/`norma`.
**Reglas de `normalize_articulo`:** minúsculas y espacios colapsados; quita los prefijos `art.`, `art`, `artículo`, `articulo`,
`norma`; quita los ordinales `º`, `ª`, `°` (U+00B0) con o sin punto previo; quita ceros a la izquierda; descarta todo lo que
venga tras el primer `.` del número (apartado y letra: `"19.4.b"` → `"19"`, `"43 bis.2"` → `"43 bis"`); sufijos latinos
`bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies`. Resultado válido: `^[1-9]\d*( (bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies))?$`;
si no, `ValueError` en español. Los ordinales en letra ("Norma quinta") no se admiten (limitación documentada, error claro).
**Tests obligatorios** (`tests/contracts/test_retrieval_filters.py`, `tests/retrieval/test_filters.py`):
- `"Art. 19"`, `"artículo 19"`, `" 19 "`, `"19.4"`, `"19.4.b"`, `"019"` → `"19"`; `"Norma 5.ª"`, `"norma 5ª"`, `"5°"` → `"5"`;
  `"43 Quinquies"` → `"43 quinquies"`; `"Art. 35 ter"` → `"35 ter"`; `"43 bis.2"` → `"43 bis"`; `"12 decies"` → `"12 decies"`.
- `"abc"`, `"art."`, `"19 bisx"`, `"0"`, `"Norma quinta"`, `""`, `"   "` → `ValidationError` en `QueryFilters`.
- `build_qdrant_filter(QueryFilters())` es `None`; con `normas=[DORA, MICA]` y `articulo="Art. 30"` genera un `must` con
  `MatchAny(any=["DORA","MICA"])` y `MatchValue(value="30")`.
- `RetrievalSettings`: `RERANK_TAU=""` y `QDRANT_API_KEY=""` → `None`; `RERANK_TAU=1.5` → error; `top_k_final=21` con
  `top_k_candidates=20` → error; `top_k_candidates=100` → error.

### T2.3 — Embedder `bge-m3` (denso + disperso) y caché de embeddings · `DeepSeek V4 Pro`
**Alcance:** `retrieval/embedder.py`, `retrieval/embedding_cache.py`, `tests/retrieval/fakes.py`.
**Interfaces producidas:**
- `@dataclass(frozen=True) EmbeddedText`: `dense: tuple[float, ...]` (norma L2 = 1), `sparse_indices: tuple[int, ...]`
  (ordenados ascendentemente, sin duplicados; puede ser vacío), `sparse_values: tuple[float, ...]` (> 0, misma longitud).
- `class Embedder(Protocol)`: `model_name: str`, `dim: int`, `precision: Literal["fp32","fp16"]`, `doc_max_length: int`,
  `encode_documents(texts: Sequence[str]) -> list[EmbeddedText]`, `encode_query(text: str) -> EmbeddedText`.
- `resolve_device(setting: str) -> str`: `"auto"` → `"cuda"` si `torch.cuda.is_available()`, si no `"mps"` si
  `torch.backends.mps.is_available()`, si no `"cpu"`; cualquier otro valor se devuelve tal cual.
- **Importaciones perezosas** (D10): `torch` y `FlagEmbedding` se importan solo dentro de los métodos que cargan el modelo, nunca a
  nivel de módulo, para que `finrag.retrieval` se importe y se teste en el Mac sin ellos.
- `BgeM3Embedder(model_name, device="auto", use_fp16=False, batch_size=8)`: carga perezosa de
  `BGEM3FlagModel(model_name, use_fp16=use_fp16, devices=[resolve_device(device)])` (**`devices`, en plural**);
  `doc_max_length=1024` para documentos y `512` para consultas; `return_dense=True, return_sparse=True, return_colbert_vecs=False`.
  `lexical_weights` es una lista de `defaultdict` con claves `str` (id de token) y valores `np.float16`/`float`: convertir a
  `int(k)`/`float(v)`, descartar pesos `<= 0`, ordenar por índice. Convertir los vectores densos a `float` de Python.
- `FakeEmbedder(dim=16)` (`doc_max_length=1024`): determinista; denso derivado de `sha256(texto)` normalizado; disperso = ids de las palabras
  alfanuméricas en minúsculas (hash estable mod 30 000) con peso `1/n`. Un texto sin palabras (`"???"`) devuelve disperso vacío
  sin errores. Textos que comparten palabras comparten índices dispersos.
- `subset_tag(exclude_unit_types: frozenset[UnitType]) -> str` = `sha256(",".join(sorted(t.value for t in exclude_unit_types)))[:6]`
  (identifica el subconjunto indexado; lo usan la caché y el nombre de colección de T2.4).
- `corpus_embedding_key(chunks_sha256: str, model_name: str, precision: str, doc_max_length: int, subset: str) -> str` =
  `sha256(f"{chunks_sha256}|{model_name}|{precision}|{doc_max_length}|{subset}|v1")[:16]`.
- `save_embeddings(path: Path, chunk_ids: Sequence[str], embeddings: Sequence[EmbeddedText]) -> None`: `.npz` con `chunk_ids`,
  `dense` (float32 N×dim) y disperso aplanado (`offsets`, `indices`, `values`); **escritura atómica** (fichero temporal en el
  mismo directorio + `os.replace`).
- `load_embeddings(path: Path, expected_chunk_ids: Sequence[str]) -> list[EmbeddedText]`: falla con `ValueError` si los
  `chunk_ids` guardados no coinciden 1 a 1 y en orden con `expected_chunk_ids`.
**Tests obligatorios:** `FakeEmbedder` determinista, norma 1 y disperso vacío para `"???"`; ida y vuelta `save → load` idéntica
(incluido un disperso vacío); `load` con ids desordenados → `ValueError`; no queda fichero temporal tras `save`; la clave cambia
con el modelo, el sha, la precisión, `doc_max_length` o el subconjunto (`subset_tag` distinto con y sin considerandos). Test `@pytest.mark.models`: `BgeM3Embedder` devuelve dim 1024, norma ≈ 1 y
disperso no vacío para `"notificación de incidentes graves"`.

### T2.4 — Indexador: colecciones versionadas, alias atómico y rollback · `DeepSeek V4 Pro`
**Alcance:** `retrieval/indexer.py`, subcomandos `index` y `rollback` en `retrieval/__main__.py`.
**Interfaces consumidas:** `Embedder`, caché de T2.3, `RetrievalSettings`.
**Interfaces producidas:**
- `load_indexable_chunks(path: Path, exclude_unit_types: frozenset[UnitType] = frozenset({UnitType.CONSIDERANDO})) -> tuple[list[LegalChunk], int]`:
  valida cada línea con `LegalChunk.model_validate`; devuelve los chunks incluidos en el orden del fichero y el nº de excluidos.
- `collection_prefix(chunks_sha256: str, embedding_model: str, subset: str) -> str` → `finrag_chunks_{sha[:12]}_{slug}_{subset}`
  (slug: última parte del modelo en minúsculas, p. ej. `bge-m3`; `subset` = `subset_tag` de T2.3);
  `new_collection_name(prefix: str, now: datetime) -> str` → `{prefix}_{now:%Y%m%dT%H%M%S%fZ}` (UTC con microsegundos; reloj
  inyectable). Si el nombre ya existiera, `build_index` falla sin tocar nada: nunca escribe en una colección existente.
- `point_id(chunk_id: str) -> str` → `str(uuid5(NAMESPACE_URL, chunk_id))`.
- Colección: `vectors_config={"dense": VectorParams(size=embedder.dim, distance=COSINE)}`,
  `sparse_vectors_config={"sparse": SparseVectorParams()}` (sin modificador IDF). Índices de payload `keyword` (con `wait=True`)
  en `norma`, `doc_id`, `article_id`, `unit_type` y `articulo`. Payload = `chunk.model_dump(mode="json")`.
- `build_index(client, chunks_path, embedder, *, alias, cache_dir, force=False, keep_previous=1, now=None, exclude_unit_types=...) -> IndexReport`:
  1. si no hay chunks indexables → `ValueError` sin tocar Qdrant;
  2. calcula sha256 de `chunks.jsonl` y el prefijo;
  3. **reutilización** (sin `force`): si el alias apunta ya a una colección con ese prefijo y `count(exact=True) == len(chunks)`,
     devuelve `reused=True` sin embeber ni escribir;
  4. si no: embeddings desde la caché (o los calcula y la guarda) y crea **siempre una colección nueva** con `new_collection_name`;
     upsert por lotes de 64 con `wait=True`;
  5. comprueba `count(exact=True) == len(chunks)`; si no coincide → excepción, **el alias no se toca** y la colección nueva
     se borra;
  6. cambio de alias en **una sola** llamada `update_collection_aliases`: `[DeleteAliasOperation, CreateAliasOperation]` si el
     alias existe (según `get_aliases()`), solo `[CreateAliasOperation]` si no;
  7. poda: entre las colecciones `finrag_chunks_*` que no son la activa, conserva las `keep_previous` de sufijo temporal más
     reciente y borra el resto.
- `rollback(client, *, alias) -> str`: conmuta el alias, en una sola llamada atómica, a la colección inactiva de sufijo temporal
  más reciente **con el mismo modelo y `subset` que la activa** (nunca vuelve a un índice con otro subconjunto de `unit_type`) y devuelve su nombre; si no hay ninguna → `RuntimeError`.
- `IndexReport(BaseModel)`: `collection`, `alias`, `chunks_sha256`, `points`, `excluded_chunks`, `reused: bool`,
  `embedded_from_cache: bool`, `elapsed_s`.
- CLI: `index [--chunks data/processed/chunks.jsonl] [--force]` (imprime el `IndexReport` en JSON) y `rollback`.
  `QdrantClient(url, api_key, timeout=qdrant_timeout_s)`.
**Tests obligatorios** (`:memory:` + `FakeEmbedder` + mini `chunks.jsonl` de fixture con 1 considerando, reloj inyectado):
excluye el considerando; ids deterministas; primera ejecución crea el alias (sin alias previo); segunda → `reused=True` sin
llamar al embedder; `force=True` con el mismo fichero → colección nueva y alias movido; cambiar el fichero → colección nueva;
con `keep_previous=1` y tres indexaciones quedan 2 colecciones (la activa y la anterior); conteo que no cuadra (embedder que
omite un vector) → excepción, alias en la colección anterior y sin colección huérfana; 0 chunks → `ValueError`; `rollback`
vuelve a la anterior y falla si no hay.

### T2.5 — Búsqueda etapa 1: denso y híbrido RRF con traza por rama · `DeepSeek V4 Pro`
**Alcance:** `retrieval/search.py`.
**Interfaces producidas:**
- `@dataclass(frozen=True) StageOneHit`: `chunk: LegalChunk`, `dense_score/dense_rank`, `sparse_score/sparse_rank`,
  `rrf_score/rrf_rank` (todos `| None`), `stage1_rank: int` (≥ 1).
- `@dataclass(frozen=True) StageOneResult`: `hits: list[StageOneHit]`, `embed_ms: float`, `search_ms: float`.
- `HybridSearcher(client, embedder, settings).search(query: str, filters: QueryFilters, mode: RetrievalMode) -> StageOneResult`.
**Algoritmo** (sobre el alias, mismo filtro en todas las peticiones, `params=SearchParams(exact=True)` en ramas y prefetches):
- `dense`: **una sola** `query_points` `using="dense"`, `limit=top_k_candidates`, `with_payload=True`.
- `hybrid` / `hybrid_rerank`: una `query_batch_points` con tres `QueryRequest`: (a) densa y (b) dispersa (`limit=top_k_candidates`,
  `with_payload=False`), y (c) `prefetch=[a, b]` + `query=RrfQuery(rrf=Rrf(k=rrf_k))`, `limit=top_k_candidates`,
  `with_payload=True`. Orden de `hits` = el de (c); a cada hit se le añade puntuación y rango (1-based) de las ramas en que
  aparece, cruzando por id de punto.
- **Guarda de consistencia:** si un hit de (c) no aparece en ninguna rama (no debería ocurrir con `exact=True`), se lanza
  `RuntimeError` con el id del punto; nunca se construye un hit sin puntuación densa ni dispersa.
- Consulta con disperso vacío en modos híbridos: no se lanza `RrfQuery` (Qdrant documenta 2+ prefetches). Se hace una única
  `query_points` densa (`with_payload=True`, `exact=True`) y se calcula en Python `rrf_rank = dense_rank` y
  `rrf_score = 1 / (rrf_k + dense_rank - 1)` (fórmula de Qdrant con rango 1-based); `sparse_*` quedan en `None`.
**Tests obligatorios** (`:memory:` + `FakeEmbedder`, índice construido con `build_index`):
- `dense` → todos los hits con `dense_*` y ninguno con `sparse_*`/`rrf_*`; se hace una sola petición (cliente espía).
- `hybrid` → cada hit en al menos una rama; el orden coincide con `qdrant_client.hybrid.fusion.reciprocal_rank_fusion` sobre las
  dos ramas con `ranking_constant_k=rrf_k`.
- Filtro `normas=[X]` → todos los hits de `X`; filtro sin coincidencias → `hits == []` sin excepción.
- Consulta `"???"` en `hybrid` → hits densos sin error.
- Determinismo: dos llamadas idénticas → misma lista.

### T2.6 — Reranker `bge-reranker-v2-m3` · `DeepSeek V4 Pro`
**Alcance:** `retrieval/reranker.py`, `FakeReranker` en `tests/retrieval/fakes.py`.
**Interfaces producidas:**
- `class Reranker(Protocol)`: `model_name: str`, `score(query: str, passages: Sequence[str]) -> list[float]` (en `[0, 1]`, mismo
  orden que `passages`; lista vacía → lista vacía sin cargar el modelo).
- `count_overlength(query: str, passages: Sequence[str], *, max_length: int | None = None) -> int` en `BgeReranker`: nº de pares
  cuyo total de tokens (consulta + pasaje + especiales) supera `max_length` (por defecto `self.max_length`). Usa solo el tokenizer
  (`AutoTokenizer`), sin cargar los pesos, para medir 512 y 640 sin duplicar memoria (lo usa T2.8).
- `BgeReranker(model_name, device="auto", use_fp16=False, max_length=512, batch_size=8)`: carga perezosa de
  `FlagReranker(model_name, use_fp16=use_fp16, devices=[resolve_device(device)])` (**`devices`, en plural**); pasa siempre
  `list[list[str]]` (también con un solo par) a `compute_score(..., normalize=True)`, con `max_length`/`batch_size` donde los
  acepte la versión instalada (compruébalo en Context7: `__init__` frente a `compute_score`); normaliza un escalar a `[float]`
  y valida `math.isfinite` y el rango `[0, 1]` (si no → `RuntimeError`).
- `FakeReranker`: puntuación = proporción de palabras de la consulta presentes en el pasaje (determinista, en `[0, 1]`).
**Tests obligatorios:** `FakeReranker` en rango y estable; lista vacía sin carga; un solo pasaje devuelve lista de 1 (con un
`FlagReranker` simulado que devuelve escalar). Test `@pytest.mark.models`: con `"¿Qué prácticas de IA están prohibidas?"`, el
pasaje del AI Act art. 5 puntúa más que uno de la Circular 5/2012 norma 1, ambos en `[0, 1]`.

### T2.7 — `Retriever`: etapa 2, gate y `RetrievalTrace` · `DeepSeek V4 Pro`
**Alcance:** `retrieval/pipeline.py`, subcomando `search` en el CLI.
**Interfaces consumidas:** `HybridSearcher` (T2.5), `Reranker` (T2.6), `RetrievalSettings`.
**Interfaz producida:** `Retriever(searcher, reranker: Reranker | None, settings).retrieve(query: str, filters: QueryFilters = QueryFilters(),
mode: RetrievalMode = RetrievalMode.HYBRID_RERANK, tau: float | None = None) -> RetrievalTrace`.
**Reglas:**
- **Validación previa** (antes de embeber, consultar Qdrant o cargar pesos): `query.strip()` no vacío; en `hybrid_rerank`,
  `reranker` presente y τ efectivo (argumento o `settings.rerank_tau`) no `None` → si no, `ValueError` en español.
- `dense` / `hybrid`: `final` = los `top_k_final` primeros hits; `final_rank = stage1_rank`; `tau`, `reranker_model` y
  `max_rerank_score` en `None`; `gate_passed = bool(final)`.
- `hybrid_rerank`: puntúa **todos** los candidatos con `chunk.embedding_text`; orden total por la clave
  `(-rerank_score, rrf_rank, chunk.chunk_id)`; `final` = los `top_k_final` primeros; `max_rerank_score` = el máximo de `final`;
  `gate_passed = max >= tau`; `reranker_model = reranker.model_name`.
- `final_rank` de cada candidato = su posición tras la última etapa del modo.
- `citation_id`: `C1..Ck` para `final` en orden de `final_rank`; el resto de candidatos, `C(k+1)…` en orden de `final_rank`.
  Un mismo chunk tiene el mismo `citation_id` en `candidates` y en `final`. `candidates` se devuelve en orden de etapa 1.
- `latencies`: `embed_ms`, `search_ms` y `rerank_ms` (solo en `hybrid_rerank`).
- Sin resultados (filtro vacío): `candidates=[]`, `final=[]`, `gate_passed=False`; en `hybrid_rerank`, `max_rerank_score=None`,
  **`rerank_ms=0.0`** y `reranker_model=reranker.model_name` (lo exige el contrato).
- El `RetrievalTrace` lo valida el propio contrato. **No se relajan sus validadores.**
- CLI: `search "consulta" [--mode hybrid_rerank] [--tau 0.5] [--norma DORA ...] [--articulo 19] [--json]` (`--norma` repetible,
  `action="append"`) imprime una tabla (rango,
  `citation_label`, dense/sparse/rrf/rerank) o el `RetrievalTrace` en JSON.
**Tests obligatorios** (fakes + `:memory:`): los tres modos devuelven un `RetrievalTrace` válido; `hybrid_rerank` sin τ o sin
reranker → `ValueError` **sin llamar al embedder** (espía); consulta `"   "` → `ValueError`; gate en el límite (`max == tau` →
`True`); un candidato con rerank alto y `rrf_rank` bajo sube a `final`; empate de rerank resuelto por `rrf_rank` y después por
`chunk_id`; mapeo `chunk_id → citation_id` idéntico en `candidates` y `final`; filtro sin resultados en los tres modos
(`rerank_ms == 0.0` en `hybrid_rerank`).

### T2.8 — Humo sobre el corpus real, servidor Qdrant y latencias · `DeepSeek V4 Pro`
**Alcance:** `tests/retrieval/test_smoke_real.py`, `tests/retrieval/test_qdrant_server.py`, subcomando `bench` en el CLI.
**Criterios de aceptación:**
- Test `models` + `corpus`: índice en `:memory:` con `BgeM3Embedder` real (fp32, usando la caché de T2.3) y las 8 consultas de
  `tests/retrieval/smoke_queries.yaml` en los tres modos (τ = 0.0: aquí solo se mide el orden). Criterio de humo: algún
  `article_id` de `expected_article_ids` está en `final` (top-5) en `hybrid_rerank` en **≥ 7 de 8** consultas. Imprime la tabla
  consulta × modo con el rango del artículo esperado. No es una métrica: las métricas son de la Fase 4.
- Caso de filtro (consulta 5, `hybrid`): sin filtro, `candidates` incluye al menos un chunk de una norma distinta de
  `DORA_RTS_ICT_CONTRACTS` (se espera DORA); con `normas=[DORA_RTS_ICT_CONTRACTS]` → `len(final) > 0`, todos los candidatos son
  de esa norma y los de otras normas han desaparecido.
- Truncado del reranker: el test imprime `count_overlength` sobre los candidatos de las 8 consultas con `max_length` 512 y 640.
- Test `qdrant` (servidor Docker real, `make qdrant-up`): `build_index` + `search` en `hybrid` con `FakeEmbedder`; el orden coincide
  con `reciprocal_rank_fusion(..., ranking_constant_k=60)` (congruencia de `Rrf(k=60)` en servidor), la consulta `"???"` en
  `hybrid` devuelve hits densos y el cambio de alias funciona sin alias previo.
- `bench`: `bench [--device cpu] [--threads N] [--repeat 3] [--rerank-max-length 512]` ejecuta las consultas de humo y
  muestra p50/p95 de `embed_ms`, `search_ms`, `rerank_ms` y total, y la **memoria RSS pico** del proceso. `--threads` fija
  `torch.set_num_threads`. El Orquestador lo ejecuta en el contenedor `ml` con `--threads 4` y **`--threads 2`**
  (aproximación a las 2 vCPU de HF Spaces), con 512 y 640, y anota todo en el entregable. Si el retrieval con 2 hilos supera
  **4 s** de P95 (deja ~4 s para LLM + verificación dentro de los 8 s), el entregable propone activar el paso (2) de ADR-001 (reranker ONNX INT8) como ticket de la Fase 3 o 4.
**Contra la fuga de datos:** las 8 consultas usan artículos secundarios (los emblemáticos quedan para el dataset dorado) y sus
`article_id` y textos no pueden aparecer, ni parafraseados, en el dataset dorado de la Fase 4. La Fase 4 lo comprueba con un
script que cruza los `article_id` esperados de ambos ficheros.

### T2.9 — Documentación de indexación y retrieval · `Haiku 5.5`
**Alcance:** sección "Indexación y búsqueda" en `backend/README.md` y propuesta para `MEMORY.md` §8 (la aplica el Orquestador).
**Criterios de aceptación:** comandos `make qdrant-up`, `make index`, `rollback`, `search`, `bench`; tiempo aproximado de la
primera indexación (dato de T2.8); cómo reconstruir en Qdrant Cloud (`QDRANT_URL` + `QDRANT_API_KEY` + `make index`, que reutiliza
la caché) y comprobar que el clúster gratuito corre Qdrant ≥ v1.17; explicación breve del alias *blue-green* y del rollback.
**Tests obligatorios:** ninguno; `make check` en verde.

---

## Consultas de humo (`backend/tests/retrieval/smoke_queries.yaml`)
Artículos **secundarios**, una consulta por norma (8 de 10 normas), parafraseadas y verificadas contra `chunks.jsonl`.
Formato: `id`, `query`, `expected_article_ids` (lista; vale cualquiera).

| # | Consulta | `expected_article_ids` |
| :--- | :--- | :--- |
| 1 | ¿Tienen que formar a su personal en IA las empresas que usan sistemas de inteligencia artificial? | `AI_ACT:art-4` |
| 2 | ¿Qué exige DORA sobre copias de seguridad y restauración de los sistemas? | `DORA:art-12` |
| 3 | ¿Qué requisitos hay sobre cifrado y gestión de claves criptográficas en las TIC? | `DORA_RTS_ICT_RISK:art-6`, `DORA_RTS_ICT_RISK:art-7` |
| 4 | ¿Qué umbrales determinan que un incidente TIC se clasifique como grave? | `DORA_RTS_INCIDENTS:art-9`, `DORA_RTS_INCIDENTS:art-8` |
| 5 | ¿Qué análisis de riesgos hay que hacer antes de contratar un proveedor TIC para funciones esenciales? | `DORA_RTS_ICT_CONTRACTS:art-5` |
| 6 | ¿Cómo deben custodiar los proveedores de criptoactivos los fondos y criptoactivos de sus clientes? | `MICA:art-70` |
| 7 | ¿Qué información sobre prevención del blanqueo de capitales debe aportar quien pide autorización como proveedor de criptoactivos? | `MICA_RTS_CASP_AUTH:art-6` |
| 8 | ¿Qué deben publicar los bancos sobre los tipos de interés y comisiones que aplican? | `BDE_CIRCULAR_5_2012:norma-3` |

## Revisión prevista (para el Auditor)
1. **Desfase servidor/cliente de Qdrant** (`Rrf(k)` ignorado) → humo local en T2.1 + test `qdrant` obligatorio en T2.8.
2. **Truncado del reranker** (consulta + pasaje > 512) → `count_overlength` medido en T2.8 con 512 y 640; decisión con datos.
3. **Índice a medias o reindexación forzada** → T2.4: colección siempre nueva, alias solo tras verificar el conteo, rollback.
4. **Filtros con formatos raros** → T2.2 cubre numéricos, ordinales con símbolo y apartados; los ordinales en letra dan error claro.
5. **Diferencias numéricas entre entornos** → fp32 por defecto y un único entorno de modelos (contenedor Linux CPU, igual que HF Spaces).

## Trazabilidad (Gemini 4 Neon, 2026-12-01)

**Pre-auditoría (rev. 1 → rev. 2):**
| Hallazgo | Resolución |
| :--- | :--- |
| P0-1 blue-green (`--force`, poda, primer alias, 0 chunks) | D5 + T2.4 pasos 1–7 |
| P0-2 `query_batch_points` (payload, dense, empates, import, versión) | D2 + T2.5 (`exact=True`, guarda, payload solo en fusión) + T2.1 (≥ v1.17, humo local) |
| P0-3 `FlagEmbedding` (`devices`, fp16, torch CUDA, contingencia) | D3 + T2.1 (pytorch-cpu, contingencia) + T2.3/T2.6 (`devices`, fp32, clave con precisión) |
| P1-1 truncado del reranker | D7 + T2.6 `count_overlength` + T2.8 |
| P1-2 latencia con 2 vCPU y RSS | T2.8 `bench --threads 2` + RSS |
| P1-3 consultas de humo / leakage | Rotadas a artículos secundarios; YAML commiteado antes de T2.8; test `qdrant` obligatorio |
| P1-4 `normalize_articulo` y settings | T2.2 (°, nonies/decies, ceros, apartados, vacíos, `top_k ≤ 99`, timeout) |
| P1-5 fail-fast, `rerank_ms=0.0`, desempate | T2.7 |
| P1-6 caché atómica, disperso vacío, `exclude_unit_types` | T2.3, T2.4, T2.5 |
| P2-1 rollback en CLI | T2.4 |
| P2-2 Qdrant Cloud ≥ v1.17 y asimetría de anexos | T2.9 + D4 (se reflejará en ADR-001) |
| P2-3 reranker opcional y `.npz` en Git | T2.7 + T2.1 |

**Reauditoría (rev. 2 → rev. 3):**

| Hallazgo | Resolución |
| :--- | :--- |
| P1-1 `doc_max_length` en `Embedder` y caché con `exclude_unit_types` | T2.3 (`doc_max_length`, `subset_tag`, clave) + T2.4 (prefijo con `subset`) |
| P1-2 `RrfQuery` con un solo prefetch | T2.5 (disperso vacío → denso + RRF en Python) + T2.8 (`"???"` contra servidor) |
| P1-3 `count_overlength` con dos instancias | T2.6 (`max_length` opcional, solo tokenizer) |
| P1-4 `smoke-3` y filtro poco exigente | `smoke_queries.yaml` (+ `art-7`) + T2.8 (el filtro debe excluir otra norma) |
| P2-1 colisión en el mismo segundo | T2.4 (microsegundos + fallo si existe) |
| P2-2 `cuda` en `resolve_device` y `--norma` repetible | T2.3 + T2.7 |
| P2-3 `torchvision`/`torchaudio` en Linux | T2.1 |
| Desafío 1 (subconjunto en el prefijo) | Aceptado: `subset` en el prefijo y `rollback` restringido al mismo subconjunto |
| Desafío 2 (umbral del plan B de latencia) | Aceptado: 4 s de P95 de retrieval. La implementación ONNX se decide en un ADR si se dispara |

## Definition of Done de la Fase 2
- `make qdrant-up && make index` construye la colección versionada y el alias desde cero; una segunda ejecución la reutiliza;
  `rollback` vuelve a la anterior.
- `search` devuelve trazas válidas en los tres modos y el humo pasa (≥ 7/8 en `hybrid_rerank`).
- `make check` en verde en el Mac (sin red, sin pesos, sin servidor); tests `models` y `corpus` en verde en el contenedor `ml`, y `qdrant` contra el Docker local.
- Latencias p50/p95 por etapa y RSS en el contenedor `ml` con 4 y 2 hilos, y medición del truncado 512/640, en `docs/phases/FASE_2_ENTREGABLE.md`.
- Decisiones D1–D10 incorporadas a ADR-001 como revisión de la Fase 2.
- Auditoría de Gemini 4 Neon sin `P0` y con los `P1` integrados o justificados.
