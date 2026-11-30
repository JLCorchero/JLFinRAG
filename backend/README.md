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
