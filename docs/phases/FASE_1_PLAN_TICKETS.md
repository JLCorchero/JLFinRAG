# Fase 1 — Plan de tickets: Corpus y Chunking por Artículo

> **Bloqueado hasta:** veredicto de Gemini 4 Neon sobre la Fase 0 sin `P0` y con los `P1` procesados.
> **Revisado** tras la auditoría de la Fase 0 (P0-3, P1-2, P1-3, P1-6).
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
- Descarga cada documento a `data/raw/{doc_id}.{html|xml}` con User-Agent genérico, timeout,
  3 reintentos con backoff y sin re-descargar si existe (salvo `--force`).
- **Resolución de la versión consolidada** (`prefer_consolidated: true`):
  - EUR-Lex: descarga `https://eur-lex.europa.eu/legal-content/ES/ALL/?uri=CELEX:{doc_id}` y extrae de la
    sección de versiones consolidadas el enlace con el CELEX `0YYYYRNNNN-AAAAMMDD` de **fecha más reciente
    que no sea futura**. Después descarga `legal-content/ES/TXT/HTML/?uri=CELEX:{celex_consolidado}`. Si no
    hay versiones consolidadas, la página falla o el enlace no tiene el formato esperado, usa `source_url`
    y lo registra con un aviso (nunca falla en silencio).
  - Tests con un fixture de la página `ALL` (con y sin consolidados). En BOE,
  intenta la API de legislación consolidada y, si no existe, usa el XML del diario. Registra en el manifest
  la versión resuelta y su fecha.
- Las peticiones a `/datosabiertos/api/legislacion-consolidada/...` llevan la cabecera `Accept: application/xml`.
- Genera `data/raw/manifest.json` con `doc_id`, URL resuelta, tipo (`consolidado`/`original`), fecha de
  la versión, fecha de descarga, `sha256`, tamaño y HTTP status. Los documentos BOE cuyo `source_url` ya
  es `/legislacion-consolidada/` (con `prefer_consolidated: false`) se registran **siempre** como
  `tipo="consolidado"` con la fecha de su última versión.
- **Lockfile del corpus:** `docs/corpus/manifest.lock.json`, versionado en Git, con `doc_id`, URL
  resuelta, tipo, fecha de versión y `sha256`. `download` sin `--update-lock` falla si el `sha256`
  descargado no coincide con el lock. `--update-lock` lo regenera y muestra un diff legible.
- **Verifica identificadores:** el texto descargado debe contener el **número de la norma** (p. ej.
  "2024/1774", "Circular 2/2016"), el **tipo de acto** (Reglamento, Reglamento Delegado, Circular) y el
  **órgano emisor** (Parlamento/Consejo, Comisión, Banco de España). Si algo no coincide, falla con un
  error explícito. Resuelve los IDs marcados como "a confirmar", con prioridad para `BOE-A-2016-1238`.
- Confirma las `fecha_aplicacion` marcadas como "verificar en T1.1" contra la disposición final y reporta
  las diferencias al Orquestador (no edita el catálogo).
**Tests obligatorios:** carga del catálogo; construcción de rutas; manifest con hash correcto;
verificación de título, número y órgano emisor (OK y KO); resolución de versión consolidada con y sin
consolidado disponible; cabecera `Accept` en la API del BOE. Todo con HTTP simulado (`httpx.MockTransport`).

### T1.5 — Fixtures offline representativos · `Haiku 5.5`
**Alcance:** `backend/tests/fixtures/` con extractos reales y recortados (licencia: reutilización de
EUR-Lex y BOE permitida citando la fuente).
**Criterios de aceptación:**
- EUR-Lex, **formato anterior a octubre de 2023**: DORA arts. 1, 19 (con apartados y letras) y 28
  (largo), un considerando y un anexo.
- EUR-Lex, **formato XHTML `eli-subdivision` posterior a 2023**: AI Act o RTS DORA 2024/1774 (un artículo
  con apartados, un considerando y un anexo).
- EUR-Lex: un extracto de una **versión consolidada** (CELEX sector 0).
- BOE **consolidado multi-versión**: Circular 2/2016, con un bloque con varias `<version>` (una derogada
  y la vigente) y un bloque derogado o con vigencia agotada.
- BOE **diario**: Circular 1/2026 (`<documento><texto><p>`), Norma 1 y una Norma con apartados.
- `backend/tests/fixtures/README.md` con origen, URL y fecha de cada extracto.
**Tests obligatorios:** test que asegura que cada fixture existe y es HTML/XML bien formado.

### T1.2 — Parser estructural EUR-Lex HTML · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/eurlex_parser.py` → lista de unidades estructurales.
**Criterios de aceptación:**
- Soporta **los dos marcados de EUR-Lex** (anterior y posterior a octubre de 2023) y las versiones consolidadas.
- Extrae artículos (`art_N`), con título/capítulo/sección heredados, rúbrica, número y apartados.
- Extrae considerandos y anexos marcados con su `UnitType` (los considerandos no se indexan en v1).
- Texto normalizado (espacios, guiones de corte, notas al pie fuera del cuerpo) sin perder numeración.
- Determinista: misma entrada → misma salida byte a byte.
**Tests obligatorios:** sobre los fixtures de ambos formatos: número exacto de artículos, jerarquía
correcta de DORA art. 19, apartado 4 identificado, considerando y anexo tipados, idempotencia.

### T1.3 — Parser estructural BOE XML (Circulares BdE) · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/boe_parser.py`.
**Criterios de aceptación:**
- **Dos esquemas:**
  - consolidado (`<bloque tipo="precepto">` → `UnitType.NORMA`, disposiciones → `DISPOSICION`);
  - diario (`<documento><texto><p class=...>`, las Normas se detectan por los párrafos de encabezado).
- En el consolidado se indexa **solo la última `<version>` vigente** de cada bloque y se **excluyen los
  bloques derogados o con vigencia agotada**, que quedan registrados en un log.
- `fecha_vigencia` = fecha de la versión consolidada indexada; en el diario, `fecha_aplicacion` del catálogo.
- Anexos excluidos de las Circulares y contados en un log (la 4/2017 se sustituyó por la 5/2012 en T1.1).
**Tests obligatorios:** sobre fixtures: Normas detectadas en ambos esquemas, numeración ("Norma 5.ª" →
`articulo="5"`, "Norma 5 bis" → `articulo="5 bis"`), jerarquía, **regresión multi-versión** (nunca se indexa
la versión derogada), exclusión de bloques derogados y de anexos, idempotencia.

### T1.4 — Sub-chunker y construcción de `LegalChunk` · `Gemini 4 Hydrogen`
**Alcance:** `backend/src/finrag/ingest/chunker.py`.
**Criterios de aceptación:**
- Una unidad ≤ 400 tokens (tokenizer de `BAAI/bge-m3`, solo tokenizer, sin cargar pesos) → 1 chunk.
- Unidad > 400 tokens → sub-chunks cortados en límites de apartado/letra; si un apartado solo excede el
  límite, corte por frases. Nunca cruza artículos. **`LegalChunk.text` es siempre literal**: la cabecera
  jerárquica solo se añade en `embedding_text` al indexar, y nunca en `text` ni en `content_hash`.
- Si un sub-chunk agrupa varios apartados, `apartado` usa un rango (`"1-3"`).
- Emite `LegalChunk` válidos (ids, `article_id`, `content_hash`, `sub_chunk_index/total`).
- Tokenizer inyectable para que los tests no descarguen modelos.
**Tests obligatorios:** unidad corta → 1 chunk; DORA art. 28 → N sub-chunks todos ≤ 400 tokens con el
mismo `article_id`; ningún chunk mezcla dos artículos; ids deterministas; reconstrucción del texto
completo a partir de sub-chunks sin pérdidas (el texto es literal; la cabecera solo vive en `embedding_text`).

### T1.6 — Tests de integridad del corpus y estadísticas · `Haiku 5.5`
**Alcance:** `backend/tests/ingest/test_integrity.py` + `backend/src/finrag/ingest/stats.py`.
**Criterios de aceptación:**
- Sobre `data/processed/chunks.jsonl` (marcados `@pytest.mark.corpus`, marcador ya registrado en
  `pyproject.toml`; se saltan si no existe el fichero):
  - **UE:** artículos contiguos sin huecos (1..N);
  - **BdE:** orden monótono, admitiendo `bis`/`ter` y huecos solo si constan en el log de derogadas;
  - sin chunks vacíos ni `chunk_id` duplicados, con todos los metadatos obligatorios y la `url_oficial`
    del catálogo.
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
