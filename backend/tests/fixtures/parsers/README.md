# Fixtures offline de los parsers (T1.5)

Extractos **recortados de documentos oficiales reales** (no inventados) para testear los parsers de
`finrag.ingest` (T1.2 EUR-Lex, T1.3 BOE, T1.4 chunker) sin red. Los originales completos están en
`data/raw/` (gitignored) y se verifican contra `docs/corpus/manifest.lock.json`. El texto dentro de
cada `<article>`/`<bloque>` es literal; solo se han eliminado elementos hermanos no necesarios y se
han conservado las cabeceras de capítulo/encabezado que dan la jerarquía.

## Origen y tabla de fixtures

Las URLs y las versiones proceden de `docs/corpus/manifest.lock.json` (sha256 = hash del documento
completo descargado).

| Fixture | Origen (`doc_id`) | URL resuelta (lockfile) | Versión / fecha | sha256 completo (lockfile) | Tamaño | Elementos incluidos |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `eurlex_original_dora.html` | `32022R2554` (DORA) · tipo `original` | `http://publications.europa.eu/resource/cellar/0caf473a-85bd-11ed-9887-01aa75ed71a1.0023.03/DOC_1` | 2022-12-27 | `167638109bd5f962ed23e59d76d6e57ed727f68de821346c4d5e3a3efde700ab` | 70 898 B | Considerando (1) `rct_1`; Capítulo I + art. 1 (3 apartados, letras y romanos); Capítulo III + arts. 17, 18 y 19 completos (art. 19 con 8 apartados); Capítulo V, Sección I + art. 28 completo (10 apartados). **Sin anexo**: DORA no tiene anexos. |
| `eurlex_consolidado_ai_act.html` | `32024R1689` (AI Act) · tipo `consolidado` | `http://publications.europa.eu/resource/cellar/b1730fb2-8f1c-11f1-9262-01aa75ed71a1.0004.02/DOC_1` | Texto consolidado 2026-07-27 | `6983066fd7657913f0d34d3fde51b79f53b2ceb21ce3c7acb80e51d9a79949af` | 58 240 B | Cabecera `<title>` con la fecha de consolidación; Capítulo II + art. 5 completo (8 apartados, con «1 bis» y «1 ter»); Capítulo III, Sección 1 + art. 6 (apartados 1–8, con «1 bis», «1 ter», «1 quater»); `anx_III` completo (Anexo III). **Sin considerandos**: el texto consolidado de EUR-Lex no incluye el preámbulo (ver «Limitaciones»). |
| `eurlex_original_rts.html` | `32024R1772` (RTS DORA, clasificación de incidentes) · tipo `original` | `http://publications.europa.eu/resource/cellar/fa35ec94-328d-11ef-a61b-01aa75ed71a1.0007.03/DOC_1` | 2024-06-25 | `cec536d1de33db588b598124e0a9a509b91e3dd6ae069b6991864bada6fe3306` | 7 682 B | Capítulo I + art. 1 (5 apartados, «Clientes, contrapartes financieras y transacciones») y art. 2 (2 apartados, «Repercusión en la reputación»). |
| `eurlex_consolidado_mica_anexo.html` | `32023R1114` (MiCA) · tipo `consolidado` | `http://publications.europa.eu/resource/cellar/92d9c8a8-8f7a-11ee-b164-01aa75ed71a1.0007.02/DOC_2` | Texto consolidado 2024-01-09 | `07d7234644b45b7c029617baef79e8cc558532c54364e187296a523e505ffe5e` | 5 811 B | `anx_IV` completo (Anexo IV) con `p.title-annex-1` seguido de `p.title-gr-seq-level-1` («REQUISITOS MÍNIMOS DE CAPITAL DE LOS PROVEEDORES DE SERVICIOS DE CRIPTOACTIVOS») y tabla. |
| `boe_consolidado_2_2016.xml` | `BOE-A-2016-1238` (Circular 2/2016) · consolidado | `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2016-1238` | Versión del lockfile 2023-12-04 | `b577293186aecf055c33c03dca8f568ba9a0de182e1d08638c04900a2a7d5aee` | 18 095 B | `nota_inicial` (`p`); encabezado «CAPÍTULO 1» (`c1`); «Norma 1» (`n1`, **2 versiones**: 2016-02-10 anterior y 2022-04-07 vigente); «Norma 3» (`n3`, **2 versiones**: 2016-02-10 y 2022-01-12); encabezado «CAPÍTULO 10» (`c1-2`) y «Norma 70» (`n7-2`, **1 sola versión**, 2022-01-12). |
| `boe_consolidado_5_2012.xml` | `BOE-A-2012-9058` (Circular 5/2012) · consolidado | `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2012-9058` | Versión del lockfile 2022-10-06 | `0d0de37f333e54def03d61d59b04baad980e603d94afdbf1bbfc2551441cb42b` | 21 593 B | Encabezados «CAPÍTULO I», «CAPÍTULO II» y «CAPÍTULO IV»; «Norma primera» (`normaprimera`, 2 versiones, sin apartados numerados); «Norma quinta» (`normaquinta`, **2 versiones**, 10 apartados numerados); «Norma octava» (`normaoctava`, **2 versiones**, párrafos **sin numerar**: variante estructural). |
| `boe_consolidado_1_2026.xml` | `BOE-A-2026-22720` (Circular 1/2026) · consolidado | `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2026-22720` | 2026-11-19 | `045be412a1f52c0fa8ae642a4394692b6f6d6a9e234010d3530befd3f7fcf75a` | 32 735 B | Encabezado «CAPÍTULO I»; «Norma primera» (`np`, apartados 1–3 con letras, 1 versión); «Norma segunda» (`ns`, 1 versión, apartados); encabezado «ANEJO» (`an`, tabla) para probar la exclusión de anexos. **Sin multi-versión**. |

Todos los XML del BOE son el formato de la API de legislación consolidada (`<response><data><metadatos>`
+ `<texto><bloque>`); se conserva el `<metadatos>` íntegro de cada documento. El XML del diario del
BOE **no** se incluye porque ningún documento del corpus lo necesita (decisión de T1.1).

## Casos de prueba cubiertos

Los tests están en `backend/tests/parsers/test_fixtures.py` (22 tests). Comprueban que cada fixture
existe, pesa menos de 150 KB, es XML/HTML bien formado (strict) y contiene los elementos clave:

- **DORA:** ids `rct_1`, `cpt_I`, `art_1`, `cpt_III`, `art_17`–`art_19`, `cpt_V`, `art_28` (una sola vez cada uno);
  art. 19 con `019.001`–`019.008` y letras `a)`; art. 28 con `028.001`–`028.010`; título `Artículo 19` (NBSP).
- **AI Act:** `art_5`, `art_6`, `anx_III`; fecha de consolidación en `<title>`; apartados `1.`–`8.` del art. 5 y
  la etiqueta `1 bis.`/`1 ter.` con espacio no separable (NBSP).
- **RTS 2024/1772:** `art_1` (apartados `001.001`–`001.005`) y `art_2` (`002.001`–`002.002`).
- **BOE 2/2016:** tipos `nota_inicial`, `encabezado`, `precepto`; «Norma 1» con dos versiones ordenadas y
  vigente `20220407`; «Norma 3» multi-versión; «Norma 70» de vigencia única.
- **BOE 5/2012:** «CAPÍTULO I» y «Norma primera»; «Norma quinta» multi-versión con apartados numerados;
  «Norma octava» multi-versión **sin** numerar.
- **BOE 1/2026:** ningún bloque con más de una versión; «Norma primera» y «Norma segunda»; encabezado «ANEJO».

Casos que los parsers deben cubrir a partir de estos fixtures:

- Regresión multi-versión (nunca indexar la versión anterior): `n1`, `n3`, `normaquinta`, `normaoctava`.
- Jerarquía (capítulo/sección heredados): `cpt_III` y `cpt_V.sct_I` en DORA; `CAPÍTULO II` / `SECCIÓN 1` en AI Act.
- Exclusión de anexos en las Circulares: `an` (1/2026) y el encabezado `ANEJO`.
- Numeración: `1 bis`, `1 ter` (AI Act, con NBSP); `Norma primera` ↔ `Norma 1`; apartados sin numerar (5/2012).

## Variantes estructurales observadas (para T1.2 y T1.3)

**EUR-Lex**
1. **Marcado original `oj-` (DORA 2022/2554, RTS 2024/1772; también 2025/305 según el mismo marcado):** artículo en
   `<p class="oj-ti-art">Artículo N</p>` dentro de `div.eli-subdivision#art_N`; rúbrica en
   `div.eli-title#art_N.tit_1` (`p.oj-sti-art`); capítulos `p.oj-ti-section-1` + `div.eli-title#cpt_X.tit_1`;
   secciones con `span.oj-expanded`. Los apartados tienen id `NNN.MMM` (`001.001`) y su etiqueta es texto
   (`1.   …`). Las letras y los romanos van en **tablas anidadas** (`<table>` con `<col>` 4 %/96 %).
   Considerandos: `div.eli-subdivision#rct_N` con tabla `(1)`. Notas al pie: `<a id="ntc…">` y
   `span.oj-super.oj-note-tag`.
2. **Marcado consolidado CONVEX (AI Act 2024/1689, 2024/1774):** artículos en `div.eli-subdivision#art_N`, pero
   **sin** `oj-ti-art`: título `p.title-article-norm` y rúbrica `p.stitle-article-norm`. Los apartados **no tienen
   id**: la etiqueta está en `span.no-parag` («1.», «1 bis.», «1 ter.») con **NBSP** dentro. Capítulos/secciones
   `p.title-division-1/2`. Anexos `div#anx_*` con `p.title-annex-1` «ANEXO III» y `p.title-annex-2`.
   Las listas usan `div.grid-container.grid-list`. Marcas de modificación `p.modref`/`span.superscript`.
3. **Nomenclatura de artículos:** `1 bis`, `1 ter`, `1 quater` aparecen como etiquetas de apartado y como
   artículos insertados; el parser debe normalizar NBSP antes de comparar.
4. **Nota de publicación:** RTS 2024/1774 usa el marcado CONVEX (42 `art_N`, 0 `oj-ti-art`), no el `oj-`.
   El RTS 2024/1772 usa el mismo marcado `oj-` que DORA. **Conclusión:** `oj-` = originales de 2022–2025;
   CONVEX = consolidados y 2024/1774. El detector debe basarse en la presencia de `oj-ti-art` / `title-article-norm`,
   no en la fecha.

**BOE (consolidado)**
5. `<bloque id tipo titulo>` con `<version id_norma fecha_publicacion fecha_vigencia>`. Las versiones aparecen en
   **orden ascendente de `fecha_vigencia`** en todos los fixtures; el parser debe ordenar por fecha y no confiar en el orden.
6. La numeración de apartados está **en el texto** en 2/2016 y 1/2026 («1. …», «a) …») pero **no existe** en
   la Norma octava de 5/2012 (los párrafos `p.parrafo`/`p.parrafo_2` van sin etiqueta). El 5/2012 sí tiene apartados
   numerados en la Norma quinta (10) y otras normas. Los parsers deben aceptar ambos casos.
7. Clases de párrafo: `articulo`, `parrafo`, `parrafo_2` (subnivel), `capitulo_num`/`capitulo_tit`, `anexo_num`/`anexo_tit`,
   `cita_con_pleca`, `nota_pie`/`nota_pie_2`, `cuerpo_tabla_izq`/`cuerpo_tabla_centro`/`cabeza_tabla`, `imagen`.
8. **Derogación:** el XML **no** marca por bloque si una norma está derogada o con vigencia agotada; solo tiene
   versiones. `estatus_derogacion` y `vigencia_agotada` están en `metadatos` del documento completo. La «Norma 70»
   de la 2/2016 tiene una única versión con `fecha_vigencia` 2022-01-12 y es el caso a decidir en T1.3 (ver «Limitaciones»).
9. Encabezados `tipo="encabezado"` con `titulo` = «CAPÍTULO N» o «ANEJO»; las Normas se titulan «Norma primera»
   (5/2012, 1/2026) o «Norma 1» (2/2016): el parser debe reconocer ambas.

## Nota de reutilización y licencia

- **UE (EUR-Lex / Cellar):** la reutilización de los documentos de la Unión está autorizada por la
  **Decisión 2011/833/UE** de la Comisión, relativa a la reutilización de documentos de la Comisión, citando la fuente
  («© Unión Europea, https://eur-lex.europa.eu») y sin alterar el sentido del contenido. Los extractos son literales.
- **BOE / Banco de España (legislación consolidada):** los textos del BOE pueden reutilizarse citando la fuente
  («Boletín Oficial del Estado», identificador `BOE-A-…`), según el aviso legal del BOE. Aquí se incluyen únicamente
  extractos recortados y citados; no sustituyen al texto oficial.
- Los fixtures son extractos de prueba (`tests/`); no forman parte del corpus publicado ni se usan para responder
  consultas. El texto vigente siempre se consulta en la `url_oficial` del catálogo.

## Limitaciones conocidas

- **Anexo en el formato `oj-`:** DORA y los RTS 2024/1772 y 2025/305 no tienen anexos en su versión original. El requisito
  de «un anexo en el formato anterior a octubre de 2023» no es satisfacible con el corpus actual; el anexo
  se prueba con el Anexo III del AI Act (formato CONVEX).
- **Considerando en el AI Act:** el texto consolidado de EUR-Lex no incluye considerandos. El considerando de prueba
  está en DORA (`rct_1`, formato `oj-`).
- **Circular 1/2026 en formato consolidado:** el plan original (T1.5) pedía el XML del diario (`<documento><texto><p>`);
  el XML del diario no se usa en el corpus, así que este fixture es consolidado. El esquema del diario **no** tiene fixture.
- **«Norma 70» (2/2016):** no se puede demostrar con el XML que esté derogada; solo que su única versión tiene fecha
  de vigencia pasada. El test de T1.3 debe basarse en el log de derogadas, no en esta inferencia.
