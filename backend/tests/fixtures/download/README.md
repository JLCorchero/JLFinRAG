# Fixtures de descarga (T1.1 / T1.1b)

Extractos mínimos recortados y sin acceso a red para los tests de `finrag.ingest.download`:

| Fichero | Origen / Propósito |
| :--- | :--- |
| `cellar_sparql_with_consolidated.json` | Respuesta JSON oficial recortada de `https://publications.europa.eu/webapi/rdf/sparql` para `32023R1114` (incluye versiones consolidadas `02023R1114-20230609` y `02023R1114-20240109`, otro acto modificado `02013L0036-20241230` y una fecha futura sintética `02023R1114-20990101`). |
| `cellar_sparql_without_consolidated.json` | Respuesta JSON de SPARQL sin versiones consolidadas (`bindings: []`). |
| `cellar_mica_consolidated.xhtml` | Cabecera XHTML recortada de la versión consolidada en español en Cellar (`CELEX:02023R1114-20240109`). |
| `cellar_dora_english.xhtml` | Cabecera XHTML recortada en inglés para comprobar el rechazo explícito cuando la descarga no está en español. |
| `eurlex_dora_header.html` | Cabecera oficial recortada de DORA (`CELEX:32022R2554`, DOUE L 333, 27.12.2022) en español. |
| `eurlex_rts_1774_header.html` | Cabecera oficial recortada del Reglamento Delegado (UE) 2024/1774 (`CELEX:32024R1774`) en español. |
| `eurlex_wrong_doc_header.html` | Cabecera recortada de un acto distinto para probar el fallo explícito de verificación de identificadores. |
| `eurlex_antibot_experimental.html` | Respuesta simulada de bloqueo/reto («experimental features» / WAF) para probar la detección sin evasión. |
| `boe_consolidated_2_2016_header.xml` | Extracto recortado del esquema XML de `/datosabiertos/api/legislacion-consolidada/id/BOE-A-2016-1238` (Circular 2/2016 del Banco de España). |
| `boe_diario_1_2026_header.xml` | Extracto recortado del esquema XML del diario oficial (`/diario_boe/xml.php?id=BOE-A-2026-22720`, Circular 1/2026 del Banco de España). |
| `boe_not_consolidated_404.xml` | Respuesta XML de error de la API consolidada del BOE cuando no existe texto consolidado. |
