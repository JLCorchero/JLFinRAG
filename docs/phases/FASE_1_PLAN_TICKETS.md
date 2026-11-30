# Fase 1 — Plan de tickets: Corpus y Chunking por Artículo

> **Bloqueado hasta:** veredicto de Gemini 4 Neon sobre la Fase 0 sin `P0` y con los `P1` procesados.
> **Reglas comunes a todos los tickets:** leer `AGENTS.md` y `MEMORY.md`; todo en español salvo
> identificadores; respetar los contratos de `backend/src/finrag/contracts/` sin modificarlos (proponer
> cambios al Orquestador); `ruff check`, `ruff format --check` y `pytest` en verde; **tests sin red**
> (usan fixtures locales); sin dependencias de pago; sin commits (integra el Orquestador).

## Grafo de dependencias
```
T1.1 (descarga) ──► T1.5 (fixtures) ──► T1.2 (parser EUR-Lex) ──┐
                                   └──► T1.3 (parser BOE) ──────┼──► T1.4 (sub-chunker) ──► T1.6 (integridad) ──► T1.7 (CLI + docs)
```

---

### T1.1 — Descarga reproducible del corpus · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/download.py`, `catalog.py` (carga y valida
`docs/corpus/catalog.yaml` con `LegalDocument`).
**Criterios de aceptación:**
- Descarga cada `source_url` a `data/raw/{doc_id}.{html|xml}` con User-Agent genérico, timeout,
  3 reintentos con backoff y sin re-descargar si existe (salvo `--force`).
- Genera `data/raw/manifest.json` con `doc_id`, URL, fecha de descarga, `sha256`, tamaño y HTTP status.
- **Verifica identificadores:** el título descargado contiene el número de la norma esperado (p. ej.
  "2024/1774", "Circular 2/2016"); si no coincide, falla con error explícito. Resuelve los IDs marcados
  como "a confirmar" en el catálogo (CELEX derivados y `BOE-A-2016-1238`).
- Para `BOE-A-2026-22720`, si la API consolidada no tiene versión, usa `diario_boe/xml.php`.
**Tests obligatorios:** carga del catálogo; construcción de rutas; manifest con hash correcto;
verificación de título (OK y KO) con respuestas HTTP simuladas (`httpx.MockTransport`).

### T1.5 — Fixtures offline representativos · `Haiku 5.5`
**Alcance:** `backend/tests/fixtures/` con extractos reales y recortados (licencia: reutilización de
EUR-Lex y BOE permitida citando la fuente).
**Criterios de aceptación:**
- EUR-Lex: DORA arts. 1, 19 (con apartados y letras) y 28 (largo), un considerando y un anexo.
- BOE: Circular 2/2016 (Norma 1 y una Norma larga con apartados) y Circular 1/2026 (Norma 1).
- `backend/tests/fixtures/README.md` con origen, URL y fecha de cada extracto.
**Tests obligatorios:** test que asegura que cada fixture existe y es HTML/XML bien formado.

### T1.2 — Parser estructural EUR-Lex HTML · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/eurlex_parser.py` → lista de unidades estructurales.
**Criterios de aceptación:**
- Extrae artículos (`art_N`), con título/capítulo/sección heredados, rúbrica, número y apartados.
- Extrae considerandos y anexos marcados con su `UnitType` (los considerandos no se indexan en v1).
- Texto normalizado (espacios, guiones de corte, notas al pie fuera del cuerpo) sin perder numeración.
- Determinista: misma entrada → misma salida byte a byte.
**Tests obligatorios:** sobre fixtures: número exacto de artículos, jerarquía correcta de DORA art. 19,
apartado 4 identificado, considerando y anexo tipados, idempotencia.

### T1.3 — Parser estructural BOE XML (Circulares BdE) · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/boe_parser.py`.
**Criterios de aceptación:**
- Mapea bloques `precepto` a `UnitType.NORMA` (y disposiciones a `DISPOSICION`), con jerarquía
  (título/capítulo/sección) y `fecha_vigencia` = fecha de la versión consolidada.
- Circular 4/2017: solo cuerpo de Normas; anexos excluidos y contados en un log.
**Tests obligatorios:** sobre fixtures: Normas detectadas, numeración ("Norma 5ª" → `articulo="5"`),
jerarquía, exclusión de anexos, idempotencia.

### T1.4 — Sub-chunker y construcción de `LegalChunk` · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/chunker.py`.
**Criterios de aceptación:**
- Una unidad ≤ 400 tokens (tokenizer de `BAAI/bge-m3`, solo tokenizer, sin cargar pesos) → 1 chunk.
- Unidad > 400 tokens → sub-chunks cortados en límites de apartado/letra; si un apartado solo excede el
  límite, corte por frases. Nunca cruza artículos. Cada sub-chunk repite una cabecera breve con la
  jerarquía y la rúbrica.
- Emite `LegalChunk` válidos (ids, `article_id`, `content_hash`, `sub_chunk_index/total`).
- Tokenizer inyectable para que los tests no descarguen modelos.
**Tests obligatorios:** unidad corta → 1 chunk; DORA art. 28 → N sub-chunks todos ≤ 400 tokens con el
mismo `article_id`; ningún chunk mezcla dos artículos; ids deterministas; reconstrucción del texto
completo a partir de sub-chunks sin pérdidas (salvo cabeceras).

### T1.6 — Tests de integridad del corpus y estadísticas · `Haiku 5.5`
**Alcance:** `backend/tests/ingest/test_integrity.py` + `backend/src/finrag/ingest/stats.py`.
**Criterios de aceptación:**
- Sobre `data/processed/chunks.jsonl` (marcados `@pytest.mark.corpus`, se saltan si no existe):
  artículos contiguos sin huecos por norma (1..N), sin chunks vacíos, sin `chunk_id` duplicados,
  todos los metadatos obligatorios presentes, `url_oficial` del catálogo.
- `stats.py` genera `docs/corpus/STATS.md`: nº de unidades y chunks por norma, distribución de tokens
  (p50/p95/max), % sub-chunkeado.
**Tests obligatorios:** los propios de integridad + un test de `stats` sobre fixtures.

### T1.7 — CLI de ingesta y documentación · `Haiku 5.5`
**Alcance:** `backend/src/finrag/ingest/__main__.py`, sección en `backend/README.md`, `Makefile`.
**Criterios de aceptación:**
- `uv run python -m finrag.ingest download|parse|all [--force]` → `data/processed/chunks.jsonl`
  (orden estable) + `docs/corpus/STATS.md`.
- Target `make ingest`. Documentados los comandos y el tiempo aproximado.
**Tests obligatorios:** test de la CLI (argparse) con descarga simulada end-to-end sobre fixtures.

---

## Definition of Done de la Fase 1
- `make ingest` reproduce `chunks.jsonl` con hash estable entre dos ejecuciones.
- Los 10 IDs del catálogo verificados (sin marcas "a confirmar").
- `docs/corpus/STATS.md` generado y revisado por el Orquestador.
- `docs/phases/FASE_1_ENTREGABLE.md` + auditoría Gemini 4 Neon sin `P0`.
