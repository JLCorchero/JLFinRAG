# Hoja de revisión 04/08 — Dataset dorado FinRAG (12 casos)

## Instrucciones para la revisión

Rellena la línea `DECISIÓN: ` al final de cada caso con una de estas tres opciones (sin dejarla vacía):

- `DECISIÓN: OK` — Aprueba el caso tal cual está.
- `DECISIÓN: DESCARTAR` (o `DECISIÓN: DESCARTAR: motivo`) — Descarta el borrador.
- `DECISIÓN: EDITAR: campo=valor; campo2=valor2` — Modifica uno o varios campos antes de aprobar.

Campos editables: `category, expected_behavior, gold_article_ids, normas_involved, notes, question, reference_answer, split`.

**Ejemplos:**
- `DECISIÓN: OK`
- `DECISIÓN: DESCARTAR: pregunta demasiado ambigua`
- `DECISIÓN: EDITAR: question=¿Qué plazo tienen las entidades para notificar un incidente grave?`
- `DECISIÓN: EDITAR: gold_article_ids=["DORA:art-19", "DORA_RTS_INCIDENTS:art-3"]; reference_answer=Nueva síntesis verificada.`

---

### LK-037 · lookup · answer

- **Pregunta:** ¿Qué aprobación societaria y criterios comerciales debe recoger la política de préstamo responsable según la Circular 5/2012?
- **Gold:** CBE 5/2012 · Norma 12 (`BDE_CIRCULAR_5_2012:norma-12`)
- **Extracto literal (≤ 600 car.):**
  > 2. Sin perjuicio de los criterios establecidos con carácter general en relación con las operaciones que entrañen riesgo de crédito en el anejo IX de la Circular 4/2004, las entidades que concedan préstamos o créditos a los clientes a quienes se refiere la norma segunda de esta Circular deberán contar, de un modo adecuado al volumen de sus operaciones, características y complejidad de las mismas, con concretas políticas, métodos y procedimientos de estudio y concesión de préstamos o créditos a dicha clientela (incluyendo una política de oferta y comercialización de
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058
- **Reference answer:** La Circular 5/2012 exige que las políticas, métodos y procedimientos de estudio y concesión de préstamos —incluida la política de oferta, comercialización y criterios de remuneración de los comercializadores— estén documentados, justificados y aprobados por el Consejo de Administración u órgano equivalente, quedando a disposición del Banco de España. A su vez, el cliente debe aportar información financiera veraz y la entidad informarle adecuadamente para permitirle comparar y decidir de forma fundada.
- **Justificación:** Evalúa gobernanza de préstamo responsable en BDE_CIRCULAR_5_2012:norma-12 (nombra CBE 5/2012).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.120 | Coseno smoke/e2e=0.520 | Coseno interno=0.564 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-038 · lookup · answer

- **Pregunta:** ¿Cómo se determina la tasa anual equivalente en descubiertos tácitos cuando la comisión gira sobre el mayor saldo deudor y cuándo debe usarse la expresión TAEVariable?
- **Gold:** CBE 5/2012 · Norma 13 (`BDE_CIRCULAR_5_2012:norma-13`)
- **Extracto literal (≤ 600 car.):**
  > Como excepción a lo anterior, cuando las comisiones giren sobre el mayor descubierto, la tasa anual equivalente se obtendrá como sumatorio de:
  > i) la tasa anual equivalente de los intereses devengados por el descubierto durante el período de liquidación de este, y
  > ii) la tasa anual equivalente de las comisiones que, a causa de la concesión del descubierto, se adeuden durante el período de liquidación de este.
  > Para la obtención de los dos sumandos anteriores, se observará lo siguiente:
  > – la tasa anual equivalente de los intereses se calculará teniendo en cuenta el saldo
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058
- **Reference answer:** Cuando en un descubierto tácito la comisión se calcula sobre el mayor descubierto, la TAE se obtiene sumando la TAE de los intereses (calculada sobre el saldo medio deudor del período) y la TAE de las comisiones (calculada suponiendo que el mayor saldo deudor se mantuvo durante todo el período). Por otro lado, si el contrato permite variaciones no cuantificables de tipo de interés, comisiones o gastos en el momento de la firma, la TAE se sustituye por TAEVariable calculada bajo el tipo inicial constante.
- **Justificación:** Lookup sobre cálculo de TAE en descubiertos y TAEVariable en BDE_CIRCULAR_5_2012:norma-13 sin nombrar la circular.
- **Anti-leakage:** 5-gramas=0.045 | Jaccard smoke/e2e=0.103 | Coseno smoke/e2e=0.527 | Coseno interno=0.553 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-001 · multi_norma · answer

- **Pregunta:** ¿Cómo desarrolla el reglamento delegado de clasificación los criterios de DORA para contabilizar clientes, contrapartes financieras y transacciones afectadas por un fallo tecnológico?
- **Gold:** DORA · Art. 18 (`DORA:art-18`); RTS DORA 2024/1772 · Art. 1 (`DORA_RTS_INCIDENTS:art-1`)
- **Extracto literal (≤ 600 car.):**
  > 1. El número de clientes afectados por el incidente a que se refiere el artículo 18, apartado 1, letra a), del Reglamento (UE) 2022/2554 reflejará el número de todos los clientes afectados, ya sean personas físicas o jurídicas, que no puedan, o no hayan podido, utilizar el servicio prestado por la entidad financiera durante el incidente o que se hayan visto afectados negativamente por el incidente. Dicho número incluirá también a terceros que estén expresamente cubiertos por el acuerdo contractual entre la entidad financiera y el cliente como beneficiarios del servicio
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** DORA fija como primer criterio de clasificación el número y pertinencia de clientes y contrapartes afectados y el volumen de transacciones impactadas. El RTS 2024/1772 precisa que deben contarse todos los clientes personas físicas o jurídicas imposibilitados de usar el servicio o perjudicados (incluidos terceros beneficiarios contractuales) y todas las contrapartes con contrato, así como las transacciones monetarias cuando al menos una parte ocurra en la UE, recurriendo a estimaciones históricas si faltan datos reales.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1772 sobre criterio de clientes y transacciones.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.179 | Coseno smoke/e2e=0.713 | Coseno interno=0.719 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-002 · multi_norma · answer

- **Pregunta:** ¿Qué cuatro propiedades de los datos exige analizar la normativa europea sobre incidentes tecnológicos para medir las pérdidas de información al clasificar su gravedad?
- **Gold:** DORA · Art. 18 (`DORA:art-18`); RTS DORA 2024/1772 · Art. 5 (`DORA_RTS_INCIDENTS:art-5`)
- **Extracto literal (≤ 600 car.):**
  > A efectos de determinar las pérdidas de datos que acarrea el incidente a que se refiere el artículo 18, apartado 1, letra d), del Reglamento (UE) 2022/2554, las entidades financieras tendrán en cuenta lo siguiente:
  > a) en relación con la disponibilidad de los datos, si el incidente ha hecho que los datos solicitados por la entidad financiera, sus clientes o sus contrapartes sean inaccesibles o inutilizables de forma temporal o permanente;
  > b) en relación con la autenticidad de los datos, si el incidente ha puesto en peligro la fiabilidad de la fuente de los datos;
  > c) en
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** El marco general de clasificación exige valorar las pérdidas de datos en términos de disponibilidad, autenticidad, integridad y confidencialidad. Su norma técnica de desarrollo concreta que debe comprobarse si los datos quedaron inaccesibles o inutilizables (disponibilidad), si se comprometió la fiabilidad de su fuente (autenticidad), si sufrieron modificaciones no autorizadas que los volvieron inexactos o incompletos (integridad) o si un tercero no autorizado accedió a ellos o los divulgó (confidencialidad).
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1772 sin nombrar las normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.172 | Coseno smoke/e2e=0.596 | Coseno interno=0.591 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-003 · multi_norma · answer

- **Pregunta:** ¿En qué condiciones puede una entidad financiera apoyarse en certificaciones o informes de auditoría de terceros proveedores al supervisar contratos críticos?
- **Gold:** DORA · Art. 28 (`DORA:art-28`); RTS DORA 2024/1773 · Art. 8 (`DORA_RTS_ICT_CONTRACTS:art-8`)
- **Extracto literal (≤ 600 car.):**
  > 3. La entidad financiera no se basará de manera indefinida únicamente en las certificaciones a que se refiere el apartado 2, letra c), ni en los informes de auditoría a que se refiere la letra d) de dicho apartado. La política solo permitirá el uso de los métodos a que se refiere el apartado 2, letras c) y d), cuando la entidad financiera:
  > a) considere satisfactorio el plan de auditoría del proveedor tercero de servicios de TIC para los acuerdos contractuales pertinentes;
  > b) garantice que las certificaciones o los informes de auditoría cubran los sistemas y controles clave
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** El régimen general de riesgo de terceros exige ejercer derechos de inspección y auditoría basados en el riesgo con auditores cualificados. El desarrollo reglamentario de contratos impide depender indefinidamente solo de certificaciones o informes del proveedor y exige verificar que cubran sistemas y controles clave, sigan normas profesionales reconocidas, no estén obsoletos y mantengan el derecho contractual de ampliar su alcance o realizar auditorías discrecionales.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1773 sobre auditorías de proveedores sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.059 | Jaccard smoke/e2e=0.103 | Coseno smoke/e2e=0.593 | Coseno interno=0.633 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-004 · multi_norma · answer

- **Pregunta:** ¿Qué factores de concentración, subcontratación y conflictos de intereses intragrupo deben evaluarse antes de contratar proveedores externos bajo DORA y el RTS DORA 2024/1773?
- **Gold:** DORA · Art. 29 (`DORA:art-29`); RTS DORA 2024/1773 · Art. 7 (`DORA_RTS_ICT_CONTRACTS:art-7`)
- **Extracto literal (≤ 600 car.):**
  > 1. La política especificará las medidas adecuadas para detectar, prevenir y gestionar los conflictos de intereses reales o potenciales que se deriven del recurso a proveedores terceros de servicios de TIC que deban adoptarse antes de celebrar los acuerdos contractuales pertinentes y establecerá un seguimiento continuo de dichos conflictos de intereses.
  > 
  > 2. Cuando los proveedores intragrupo de servicios de TIC presten servicios de TIC que sustenten funciones esenciales o importantes, la política especificará que las decisiones sobre las condiciones de los servicios de TIC,
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** Antes de contratar servicios que sustenten funciones esenciales, DORA obliga a valorar si el proveedor es difícilmente sustituible, si acumula múltiples contratos críticos, los riesgos de cadenas largas de subcontratación (especialmente en terceros países) y el régimen concursal para recuperar datos. En paralelo, el RTS DORA 2024/1773 exige definir medidas para prevenir y vigilar conflictos de intereses antes y durante el contrato y asegurar que las condiciones, incluidas las económicas, con proveedores intragrupo se fijen de forma objetiva.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1773 sobre concentración y conflictos de intereses.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.148 | Coseno smoke/e2e=0.545 | Coseno interno=0.746 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-005 · multi_norma · answer

- **Pregunta:** ¿Qué salvaguardias de aprobación independiente, pruebas y gestión de emergencias integran los procedimientos de cambio tecnológico?
- **Gold:** DORA · Art. 9 (`DORA:art-9`); RTS DORA 2024/1774 · Art. 17 (`DORA_RTS_ICT_RISK:art-17`)
- **Extracto literal (≤ 600 car.):**
  > b) mecanismos para garantizar la independencia de las funciones que aprueban los cambios y las funciones responsables de solicitar y aplicar dichos cambios;
  > c) una descripción clara de las funciones y responsabilidades a fin de garantizar:
  > i) la especificación y planificación de los cambios,
  > ii) el diseño de una transición adecuada,
  > iii) el sometimiento a prueba y la ultimación de los cambios de manera controlada,
  > iv) la existencia de un aseguramiento eficaz de la calidad;
  > d) la documentación y comunicación de los detalles de los cambios, en particular:
  > i) el objeto y
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** El principio de protección exige procesos documentados y aprobados por la dirección para registrar, probar, aprobar y verificar cambios en software, hardware o parámetros de seguridad. El reglamento técnico detalla que la función que aprueba debe ser independiente de quien solicita o ejecuta el cambio, que han de documentarse alcance, calendario y planes de reversión ante fallos, y que los cambios de emergencia requieren salvaguardias específicas y revisión, evaluación y aprobación posterior.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1774 sobre gestión de cambios sin nombrar las normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.191 | Coseno smoke/e2e=0.556 | Coseno interno=0.606 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-006 · multi_norma · answer

- **Pregunta:** ¿Qué umbrales de alerta, fuentes internas o externas y criterios de activación exige la normativa de resiliencia digital para detectar actividades anómalas?
- **Gold:** DORA · Art. 10 (`DORA:art-10`); RTS DORA 2024/1774 · Art. 23 (`DORA_RTS_ICT_RISK:art-23`)
- **Extracto literal (≤ 600 car.):**
  > 5. Las entidades financieras tendrán en cuenta todos los criterios que se indican a continuación para activar los procesos destinados a detectar y responder a incidentes relacionados con las TIC a que se refiere el artículo 10, apartado 2, del Reglamento (UE) 2022/2554:
  > a) indicios de que puede haberse llevado a cabo una actividad malintencionada en una red o sistema de TIC, o de que dicha red o sistema de TIC puede haberse visto comprometido;
  > b) detección de pérdidas de datos en relación con la disponibilidad, autenticidad, integridad y confidencialidad de los datos;
  > c)
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** Las entidades deben contar con mecanismos multicapa sometidos a pruebas periódicas que definan umbrales y alertas automáticas para el personal de respuesta. El desarrollo técnico concreta que deben monitorizarse registros internos, reportes de usuarios, inteligencia de amenazas y avisos de proveedores terceros con alertas sobre integridad de logs, priorizando incidencias según tiempo de resolución y activando la respuesta ante indicios de actividad maliciosa, pérdida de datos, impacto en operaciones o indisponibilidad de redes.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1774 sobre detección de anomalías sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.148 | Coseno smoke/e2e=0.604 | Coseno interno=0.591 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-007 · multi_norma · answer

- **Pregunta:** ¿Qué detalle organizativo e independencia de control interno debe aportar un solicitante bajo el RTS MiCA 2025/305 para cumplir las exigencias de gobierno de MiCA?
- **Gold:** MiCA · Art. 68 (`MICA:art-68`); RTS MiCA 2025/305 · Art. 4 (`MICA_RTS_CASP_AUTH:art-4`)
- **Extracto literal (≤ 600 car.):**
  > iii) una explicación en la que se especifique:
  > 1) cómo garantiza el solicitante que las funciones de control interno operan de forma independiente y separada de las funciones bajo su control;
  > 2) si las funciones de control interno tienen acceso a los recursos y la información necesarios;
  > 3) si esas funciones de control interno pueden informar directamente al órgano de dirección del solicitante al menos una vez al año y de manera puntual, en particular, cuando detecten un riesgo significativo de incumplimiento por parte del solicitante de sus obligaciones en virtud del
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** MiCA obliga al órgano de dirección a evaluar y revisar periódicamente la eficacia de sus políticas y procedimientos internos con personal cualificado y registro de operaciones durante cinco años (ampliables a siete). El RTS MiCA 2025/305 exige presentar organigrama, currículos de responsables de control, canales de reporte de infracciones y la justificación de que las funciones de control interno operan de forma independiente, disponen de recursos y reportan directamente al órgano de dirección al menos anualmente y de manera puntual ante riesgos graves.
- **Justificación:** Cruce MiCA <-> RTS MiCA 2025/305 sobre gobernanza y control interno.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.121 | Coseno smoke/e2e=0.507 | Coseno interno=0.742 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-008 · multi_norma · answer

- **Pregunta:** ¿Qué garantías de gratuidad, acceso a formularios, plazos y cualificación del responsable aplican al servicio de reclamaciones de clientes de criptoactivos?
- **Gold:** MiCA · Art. 71 (`MICA:art-71`); RTS MiCA 2025/305 · Art. 11 (`MICA_RTS_CASP_AUTH:art-11`)
- **Extracto literal (≤ 600 car.):**
  > 3. Los proveedores de servicios de criptoactivos informarán a sus clientes de la posibilidad de presentar una reclamación. Los proveedores de servicios de criptoactivos pondrán a disposición de los clientes una plantilla para la presentación de reclamaciones y llevarán un registro de todas las reclamaciones recibidas, así como de las medidas que se adopten en respuesta a ellas.
  > 
  > 4. Los proveedores de servicios de criptoactivos investigarán todas las reclamaciones de manera oportuna e imparcial, y comunicarán el resultado de dichas investigaciones a sus clientes en un plazo
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** La norma principal garantiza a los clientes la presentación gratuita de reclamaciones mediante una plantilla publicada, registro de quejas y respuestas e investigación imparcial en plazo razonable. El reglamento delegado de autorización exige acreditar los recursos técnicos y humanos asignados, el currículo del responsable de gestión, la visibilidad informativa en web y dispositivos, el calendario previsto de investigación y decisión y las vías de solución comunicadas al reclamante.
- **Justificación:** Cruce MiCA <-> RTS MiCA 2025/305 sobre reclamaciones sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.160 | Coseno smoke/e2e=0.712 | Coseno interno=0.679 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-009 · multi_norma · answer

- **Pregunta:** ¿Qué documentos de custodia, subcustodia y responsabilidad ante pérdidas deben remitirse al supervisor según MiCA y el RTS MiCA 2025/305?
- **Gold:** MiCA · Art. 75 (`MICA:art-75`); RTS MiCA 2025/305 · Art. 12 (`MICA_RTS_CASP_AUTH:art-12`)
- **Extracto literal (≤ 600 car.):**
  > b) la política de custodia y administración del solicitante, incluida una descripción de las fuentes detectadas de riesgos operativos y de TIC para la guarda y el control de los criptoactivos o los medios de acceso a los criptoactivos de los clientes, junto con una descripción de:
  > i) las políticas y procedimientos y una descripción de las disposiciones para cumplir lo dispuesto en el artículo 75, apartado 8, del Reglamento (UE) 2023/1114;
  > ii) las políticas y procedimientos y una descripción de los sistemas y controles para gestionar los riesgos operativos y de TIC, en
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** MiCA obliga a celebrar contratos escritos con contenido mínimo, redactar una política de custodia con resumen electrónico para el cliente, responder por pérdidas imputables hasta el valor de mercado y subcontratar únicamente a custodios autorizados. El RTS MiCA 2025/305 exige aportar el acuerdo estándar, el resumen de la política, los controles frente a riesgos TIC y de subdelegación (con lista de delegados y conflictos de intereses) y los procedimientos para ejercer derechos y devolver activos o claves.
- **Justificación:** Cruce MiCA <-> RTS MiCA 2025/305 sobre política de custodia.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.148 | Coseno smoke/e2e=0.482 | Coseno interno=0.665 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-010 · multi_norma · answer

- **Pregunta:** ¿Cómo se relacionan los deberes permanentes de resiliencia tecnológica de los prestadores de servicios sobre criptoactivos con la auditoría y las pruebas de penetración en tres fases del expediente inicial?
- **Gold:** MiCA · Art. 68 (`MICA:art-68`); RTS MiCA 2025/305 · Art. 9 (`MICA_RTS_CASP_AUTH:art-9`)
- **Extracto literal (≤ 600 car.):**
  > iv) pruebas de penetración de los activos de TIC que sustentan funciones esenciales e importantes, tal como se definen en el artículo 3, punto 17, del Reglamento (UE) 2022/2554, de conformidad con todos los siguientes métodos de prueba de auditoría:
  > 1) fase de caja negra: el auditor no dispone de más información que las direcciones IP y las URL asociadas al objetivo auditado.
  > Esta fase suele ir precedida por el descubrimiento de información y la identificación del objetivo mediante la consulta de los servicios del sistema de nombres de dominio (DNS), el escaneado de los
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** Durante su actividad, estos prestadores deben mantener sistemas TIC resilientes, planes de continuidad y recuperación conforme al marco europeo de resiliencia digital financiera. Para demostrarlo al solicitar autorización, deben entregar documentación técnica, descripción de seguridad y acuerdos de externalización crítica y, si disponen de ella, una auditoría de ciberseguridad con revisión de contratos inteligentes y pruebas de penetración en fases de caja negra, caja gris y caja blanca.
- **Justificación:** Cruce MiCA <-> RTS MiCA 2025/305 sobre requisitos TIC sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.156 | Coseno smoke/e2e=0.653 | Coseno interno=0.673 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---
