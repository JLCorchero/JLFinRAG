# Fase 1 — Entregable: Corpus y Chunking por Artículo

- **Fecha:** 2026-11-30 · **Rama:** `fase-1-corpus` · **Run Orca:** `run_c0b2d86477dc`
- **Orquestador:** Opus 5.5 · **Implementadores:** Gemini 4 Hydrogen (T1.1–T1.4), Haiku 5.5 (T1.5, T1.6, T1.7)
- **Estado:** auditoría de Gemini 4 Neon `APROBADO CON CONDICIONES` (0 P0, 6 P1, 3 P2) → condiciones integradas (§8) → **Fase 1 CERRADA**

## 1. Resultado
`make ingest` descarga, verifica, parsea y trocea los 10 documentos oficiales en **733 unidades estructurales →
1.688 chunks** (1.691 antes de T1.8) (`data/processed/chunks.jsonl`), de forma **determinista**: dos ejecuciones dan el mismo sha256
`3388ebdba86655e52288864fc2fd9720596b1ebfa073c8df81d421c1524d5748` (tras T1.8). Las estadísticas completas están en
`docs/corpus/STATS.md` (generado).

| Norma | Tipo de versión | Fecha de versión | Unidades | Chunks | Excluidas |
| :--- | :--- | :--- | ---: | ---: | :--- |
| AI Act (32024R1689) | consolidado | 2026-07-27 | 133 (119 arts. + 14 anexos) | 344 | — |
| DORA (32022R2554) | original | 2022-12-27 | 170 (64 arts. + 106 cdos.) | 290 | — |
| MiCA (32023R1114) | consolidado | 2024-01-09 | 156 (150 arts. + 6 anexos) | 451 | — |
| RTS DORA 2024/1774 | consolidado | 2024-06-25 | 42 | 99 | — |
| RTS DORA 2024/1772 | original | 2024-06-25 | 31 | 35 | — |
| RTS DORA 2024/1773 | original | 2024-06-25 | 24 | 32 | — |
| RTS MiCA 2025/305 | original | 2025-03-31 | 35 | 59 | — |
| CBE 2/2016 (BOE-A-2016-1238) | consolidado | 2023-12-04 | 97 (86 Normas + 11 disp.) | 230 | 5 suprimidas + 9 anejos |
| CBE 5/2012 (BOE-A-2012-9058) | consolidado | 2022-10-06 | 22 | 67 | 9 anejos |
| CBE 1/2026 (BOE-A-2026-22720) | consolidado | 2026-11-19 | 23 | 84 | 1 anejo |

Tokens por chunk (tokenizer de bge-m3): p50 274 · p95 391 · máx. 400. El 46,8 % de las unidades se sub-chunkea.
Ningún `embedding_text` (cabecera + texto) supera los 512 tokens del reranker.

## 2. Decisiones
### Tomadas por el usuario (consultadas)
| Decisión | Motivo |
| :--- | :--- |
| Textos UE desde **Cellar** (repositorio abierto oficial de la Oficina de Publicaciones), con la versión consolidada localizada por **SPARQL** | eur-lex.europa.eu bloquea las descargas automáticas con un reto AWS WAF, que no se evade |
| **Circular 5/2012** (transparencia bancaria y préstamo responsable) **sustituye a la 4/2017** | La 4/2017 no tiene texto consolidado en el BOE y se ha modificado varias veces: indexarla supondría citar redacciones superadas |

### Tomadas por el Orquestador
- El parser del BOE solo soporta el XML consolidado (las tres Circulares lo tienen); el XML del diario queda fuera de alcance.
- Tipo intermedio común `ParsedUnit`/`ParseResult` (`ingest/units.py`) para los dos parsers.
- `LegalChunk.embedding_header` en el contrato: el chunker descuenta la cabecera del presupuesto para no pasar de 512.
- Cortes jerárquicos del chunker: frases → elementos de lista → ";" en línea → ventana (último recurso).
- `fecha_vigencia` por unidad en el BOE (fecha de la versión vigente de cada bloque); en UE, la fecha de la versión
  consolidada o `fecha_aplicacion` si es original (ADR-001).
- `chunks.jsonl` incluye los considerandos; se excluirán del índice en la Fase 2 por `unit_type`.

## 3. Archivos (resumen)
```
backend/src/finrag/ingest/{__init__,__main__,catalog,download,units,eurlex_parser,boe_parser,_boe_ordinals,chunker,pipeline,stats}.py
backend/tests/ingest/{test_catalog_loader,test_download,test_chunker,test_cli,test_stats,test_integrity}.py
backend/tests/parsers/{test_fixtures,test_eurlex_parser,test_boe_parser}.py
backend/tests/fixtures/{download,parsers}/   (extractos reales recortados + README de origen)
docs/corpus/{catalog.yaml,manifest.lock.json,STATS.md}
backend/src/finrag/contracts/legal.py        (Norma.BDE_CIRCULAR_5_2012, embedding_header)
Makefile (ingest, ingest-parse) · backend/README.md (sección de ingesta) · pyproject.toml/uv.lock (httpx, lxml, tokenizers, huggingface-hub)
```

## 4. Comandos ejecutados y salidas
```bash
uv run python -m finrag.ingest download --update-lock   # descarga real (T1.1c) → 10/10 verificados
uv run python -m finrag.ingest parse                    # ×2 → sha256 6692df628dbc024e… idéntico
uv run ruff check .            # All checks passed!
uv run ruff format --check .   # todo formateado
uv run pytest                  # 223 passed, 1 deselected (network), sin red
uv run pytest -m corpus -o addopts="-q --strict-markers"   # 12 passed (integridad sobre el corpus real)
```

## 5. Verificaciones independientes del Orquestador
- **Parser BOE:** el número de bloques `precepto` del XML cuadra exactamente con las unidades indexadas más las
  suprimidas (102 = 97 + 5; 22 = 22; 23 = 23). La Norma 1 de la 2/2016 se toma de la versión 2022-04-07, no de la de 2016.
- **Parser EUR-Lex:** ninguna unidad de los 7 textos contiene marcas de modificación, HTML, NBSP ni guiones blandos.
  DORA art. 19 conserva el capítulo, la rúbrica y los apartados 1–8. Las diferencias con el número de artículos base
  (AI Act 119 frente a 113, MiCA 150 frente a 149) son artículos "bis…quinquies" de las versiones consolidadas.
- **Chunker:** se detectó y corrigió un defecto. Las listas jurídicas (p. ej. DORA art. 3, definiciones, 3.468 tokens) se
  cortaban por ventana a mitad de una definición (~200 cortes en el corpus). Tras la corrección quedan 0 cortes por ventana.
  Los 10 chunks del art. 3 empiezan cada uno en una definición completa y terminan en ";".

## 6. Limitaciones conocidas
- **DORA en versión original:** Cellar no sirve el XHTML de su consolidado (404). Queda registrado con aviso en el manifest.
- **Fórmulas como imagen:** 9 párrafos del BOE (Norma 8 de la 2/2016 y disposiciones transitorias 2.ª y 3.ª de la 5/2012)
  son imágenes sin texto: no son citables.
- **Anejos de las Circulares excluidos** (19 en total) y **considerandos sin indexar en v1**.
- Los consolidados de AI Act y MiCA no incluyen considerandos (EUR-Lex no los consolida).

## 7. Riesgos para la Fase 2
- 1.691 chunks × (denso 1024 + disperso) siguen muy por debajo del 1 GB de Qdrant Cloud Free.
- Indexar con bge-m3 en CPU llevará minutos; hay que medirlo y documentarlo.
- El lockfile hará fallar la ingesta si un texto oficial cambia (es intencionado): habrá que revisar y actualizar el lock a propósito.

## 8. Auditoría (Gemini 4 Neon: APROBADO CON CONDICIONES, 0 P0)
| ID | Resolución | Responsable |
| :--- | :--- | :--- |
| P1-1 | `parse_boe(..., as_of)` descarta las versiones futuras (*vacatio legis*) | T1.8 ✅ (Hydrogen medium) |
| P1-2 | Rúbrica de los anexos CONVEX (`title-gr-seq-level-1`): MiCA I–VI y AI Act XIV | T1.8 ✅ |
| P1-3 | Sin chunks huérfanos de solo epígrafe (p. ej. "A) Entidades cedentes.", 8 tokens) | T1.8 ✅ |
| P1-4 | **Decisión del usuario:** `fecha_vigencia` UE consolidado = la más tardía entre versión y aplicación; resumen con el máximo por documento | T1.8 ✅ + ADR-001 |
| P1-5 | El lock verifica también el tipo y la fecha de versión; el raw local sin manifest se recupera del lock | T1.8 ✅ |
| P1-6 | Integridad: limpieza de texto, Normas desde 1, raw = lock, `embedding_text ≤ 512` | T1.8 ✅ |
| P2-1 | Cabecera del catálogo y `MEMORY.md` al día | Orquestador ✅ |
| P2-2 | **Decisión del usuario:** marcador `[Fórmula publicada como imagen…]` + caso trampa en el dataset; `ConfigDict` en los modelos de `download.py` | T1.8 ✅ + ADR-001/003 |
| P2-3 | `Counter` en integridad; la normalización del filtro `articulo` se define en el plan de la Fase 2 | T1.8 ✅ + plan F2 |

**Verificación del Orquestador tras T1.8:** ruff limpio, tests en verde, 15 tests @corpus en verde; dos ejecuciones de
`parse` dan el mismo sha256 `3388ebdb…`; "A) Entidades cedentes." queda unido a su apartado 1; los 6 anexos de MiCA tienen
rúbrica; vigencias RTS 2024/1774 → 2024-07-15, MiCA → 2024-12-30, AI Act → 2026-08-02; marcador de fórmula en los 5
chunks afectados; chunks < 30 tokens: de 11 a 9.

**Respuestas a las preguntas de desafío:**
1. *¿Qué fecha mostrar en los consolidados UE?* La más tardía entre versión y aplicación (decisión del usuario, ADR-001).
2. *¿Riesgo de que el LLM invente fórmulas en imagen?* Marcador explícito en el texto y caso trampa obligatorio en el
   dataset dorado (ADR-003 §4).
3. *¿Reindexación ante cambios del lock?* En la Fase 2: recreación completa en una colección nueva versionada por el
   sha256 de `chunks.jsonl` y cambio atómico de alias en Qdrant (*blue-green*), sin upserts parciales. El CI solo usa
   fixtures y un mini-corpus versionado, nunca la red.
