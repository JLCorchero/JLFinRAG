# Hoja de revisión 05/08 — Dataset dorado FinRAG (12 casos)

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

### MN-011 · multi_norma · answer

- **Pregunta:** ¿Qué paralelismos existen entre las medidas frente al envenenamiento de datos en modelos algorítmicos de alto riesgo y las defensas de segmentación y aislamiento de redes en entidades financieras?
- **Gold:** RIA · Art. 15 (`AI_ACT:art-15`); DORA · Art. 9 (`DORA:art-9`)
- **Extracto literal (≤ 600 car.):**
  > Entre las soluciones técnicas destinadas a subsanar vulnerabilidades específicas de la IA figurarán, según corresponda, medidas para prevenir, detectar, combatir, resolver y controlar los ataques que traten de manipular el conjunto de datos de entrenamiento («envenenamiento de datos»), o los componentes entrenados previamente utilizados en el entrenamiento («envenenamiento de modelos»), la información de entrada diseñada para hacer que el modelo de IA cometa un error («ejemplos adversarios» o «evasión de modelos»), los ataques a la confidencialidad o los defectos en el
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** La regulación de inteligencia artificial exige proteger los sistemas de alto riesgo contra manipulaciones del conjunto de entrenamiento (envenenamiento de datos o modelos), ejemplos adversarios y ataques de confidencialidad, además de dotarlos de redundancia técnica frente a fallos. De forma paralela, la normativa de resiliencia operativa financiera impone segmentar y aislar instantáneamente las redes ante ciberataques, proteger las claves criptográficas y restringir accesos lógicos y físicos para evitar contagios y corrupción de datos.
- **Justificación:** Cruce AI Act <-> DORA sobre ciberseguridad sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.161 | Coseno smoke/e2e=0.470 | Coseno interno=0.638 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-012 · multi_norma · answer

- **Pregunta:** ¿Qué obligaciones de registro automático de eventos aplican por separado a los sistemas algorítmicos de alto riesgo y al seguimiento interno de incidentes tecnológicos en banca?
- **Gold:** RIA · Art. 12 (`AI_ACT:art-12`); DORA · Art. 17 (`DORA:art-17`)
- **Extracto literal (≤ 600 car.):**
  > 2. Para garantizar un nivel de trazabilidad del funcionamiento del sistema de IA de alto riesgo que resulte adecuado para la finalidad prevista del sistema, las capacidades de registro permitirán que se registren acontecimientos pertinentes para:
  > a) la detección de situaciones que puedan dar lugar a que el sistema de IA de alto riesgo presente un riesgo en el sentido del artículo 79, apartado 1, o a una modificación sustancial;
  > b) la facilitación de la vigilancia poscomercialización a que se refiere el artículo 72, y
  > c) la vigilancia del funcionamiento de los sistemas de
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Por un lado, los sistemas de inteligencia artificial de alto riesgo deben generar automáticamente archivos de registro durante todo su ciclo de vida para detectar situaciones de riesgo, facilitar la vigilancia poscomercialización y controlar su funcionamiento operativo. Por otro lado, las entidades financieras deben registrar todos los incidentes TIC y ciberamenazas importantes dentro de un proceso estructurado para rastrear, clasificar, documentar causas subyacentes y escalar los incidentes graves.
- **Justificación:** Cruce AI Act <-> DORA sobre registro y trazabilidad sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.176 | Coseno smoke/e2e=0.627 | Coseno interno=0.699 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-013 · multi_norma · answer

- **Pregunta:** ¿Cómo delimita el Reglamento de IA el deber de notificar incidentes graves cuando un proveedor financiero ya está sujeto a las obligaciones de reporte de DORA?
- **Gold:** RIA · Art. 73 (`AI_ACT:art-73`); DORA · Art. 19 (`DORA:art-19`)
- **Extracto literal (≤ 600 car.):**
  > 9. En el caso de los sistemas de IA de alto riesgo a que se refiere el anexo III, introducidos en el mercado o puestos en servicio por proveedores que estén sujetos a instrumentos legislativos de la Unión por los que se establezcan obligaciones de información equivalentes a las establecidas en el presente Reglamento, la notificación de incidentes graves se limitará a los mencionados en el artículo 3, punto 49, letra c).
  > 
  > 10. En el caso de los sistemas de IA de alto riesgo que sean componentes de seguridad de dispositivos, o que en sí mismos sean dispositivos, regulados por
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Mientras DORA obliga a las entidades financieras a remitir notificación inicial, informe intermedio e informe final a su autoridad competente ante cualquier incidente TIC grave, el Reglamento de IA prevé una coordinación para evitar duplicidades. En concreto, cuando los proveedores de sistemas de alto riesgo del anexo III ya estén sujetos a obligaciones de información equivalentes en otra norma de la Unión, la notificación de incidentes graves bajo el Reglamento de IA se limita únicamente a los supuestos de incumplimiento de derechos fundamentales.
- **Justificación:** Cruce AI Act <-> DORA sobre notificación de incidentes graves.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.121 | Coseno smoke/e2e=0.709 | Coseno interno=0.694 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-014 · multi_norma · answer

- **Pregunta:** ¿Cómo permite la legislación europea a una entidad financiera aprovechar su gobernanza interna de riesgos tecnológicos para cumplir las obligaciones de vigilancia y conservación de logs al desplegar IA de alto riesgo?
- **Gold:** RIA · Art. 26 (`AI_ACT:art-26`); DORA · Art. 5 (`DORA:art-5`)
- **Extracto literal (≤ 600 car.):**
  > En el caso de los responsables del despliegue que sean entidades financieras sujetas a requisitos relativos a su gobernanza, sus sistemas o sus procesos internos en virtud del Derecho de la Unión en materia de servicios financieros, se considerará que se ha cumplido la obligación de vigilancia prevista en el párrafo primero cuando se respeten las normas sobre sistemas, procesos y mecanismos de gobernanza interna de acuerdo con el Derecho pertinente en materia de servicios financieros.
  > 6. Los responsables del despliegue de sistemas de IA de alto riesgo conservarán los
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Las normas sobre despliegue de sistemas algorítmicos de alto riesgo establecen que las entidades financieras sujetas a requisitos de gobernanza interna bajo el Derecho de servicios financieros cumplen sus obligaciones de vigilancia operativa y conservación de archivos de registro (mínimo seis meses) integrándolas en sus sistemas y documentación de gobernanza financiera. Esto enlaza con la responsabilidad última del órgano de dirección en la gobernanza, supervisión y canales de reporte del marco interno de riesgo tecnológico.
- **Justificación:** Cruce AI Act <-> DORA sobre gobernanza financiera y despliegue sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.128 | Coseno smoke/e2e=0.600 | Coseno interno=0.763 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-015 · multi_norma · answer

- **Pregunta:** ¿Qué coincidencias presentan la Circular 2/2016 y DORA respecto a auditoría in situ de subcontratistas, planes de contingencia y condiciones de extinción al externalizar funciones esenciales?
- **Gold:** CBE 2/2016 · Norma 43 quater (`BDE_CIRCULAR_2_2016:norma-43-quater`); DORA · Art. 30 (`DORA:art-30`)
- **Extracto literal (≤ 600 car.):**
  > a) Incluir una cláusula que contemple el acceso directo y sin restricciones de la entidad y de las autoridades competentes, y cualquier otra persona nombrada por ellas, a la información de la entidad de crédito en poder de los proveedores, así como la posibilidad de verificar, en los propios locales de estos, la idoneidad de los sistemas, herramientas o aplicaciones utilizados en la prestación de los servicios o funciones delegados. Si se permite la subcontratación de una función esencial o importante, o de partes significativas de ella, las entidades exigirán que sus
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** Tanto la Circular 2/2016 (para delegación de funciones esenciales) como DORA (para servicios TIC críticos) exigen incluir cláusulas escritas de acceso directo e ilimitado para inspecciones y auditorías in situ de la entidad y del supervisor, trasladables a subcontratistas cuando se permita subcontratar. Ambas normas obligan asimismo a que el proveedor mantenga planes de contingencia probados y a prever condiciones claras de desistimiento o salida ordenada con transición suficiente.
- **Justificación:** Cruce BdE (CBE 2/2016) <-> UE (DORA) sobre contratos de funciones esenciales.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.129 | Coseno smoke/e2e=0.592 | Coseno interno=0.695 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-016 · multi_norma · answer

- **Pregunta:** ¿Cómo se complementan las tres unidades de control interno de la Circular 2/2016 con el papel del órgano de dirección definido en DORA?
- **Gold:** CBE 2/2016 · Norma 28 (`BDE_CIRCULAR_2_2016:norma-28`); DORA · Art. 5 (`DORA:art-5`)
- **Extracto literal (≤ 600 car.):**
  > a) Disponer de una unidad que desempeñe la función de cumplimiento normativo, de una función de auditoría interna y de una unidad u órgano que asuma la función de gestión de riesgos, de conformidad esta última con lo previsto en el artículo 38.1 de la Ley 10/2014 y la norma 27.1 de esta circular.
  > b) Contar con procedimientos sólidos y adecuados, establecidos por escrito.
  > i. Para el ejercicio de la función de cumplimiento normativo.
  > ii. Para que en el ejercicio de la función de auditoría interna se garantice que las políticas, procedimientos y sistemas establecidos para la
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** La Circular 2/2016 exige a las entidades de crédito contar con una unidad de cumplimiento normativo, una función de auditoría interna y una unidad u órgano de gestión de riesgos con procedimientos escritos para evaluar y reportar riesgos relevantes. DORA refuerza esa estructura en el ámbito tecnológico atribuyendo al órgano de dirección la responsabilidad última sobre la gestión del riesgo TIC, la aprobación de auditorías internas TIC, la asignación presupuestaria y la formación continua de los propios consejeros.
- **Justificación:** Cruce BdE (CBE 2/2016) <-> UE (DORA) sobre gobierno interno.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.103 | Coseno smoke/e2e=0.625 | Coseno interno=0.695 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-017 · multi_norma · answer

- **Pregunta:** ¿Qué deberes adicionales convergen cuando un banco español adopta un sistema automatizado de evaluación de solvencia crediticia para particulares?
- **Gold:** CBE 5/2012 · Norma 12 (`BDE_CIRCULAR_5_2012:norma-12`); RIA · Art. 27 (`AI_ACT:art-27`)
- **Extracto literal (≤ 600 car.):**
  > 1. A efectos de asegurar la adecuada aplicación práctica del concepto de préstamo responsable a que se refiere el capítulo I del título III de la Orden, las entidades, cuando ofrezcan y concedan préstamos o créditos a la clientela y, en su caso, presten servicios accesorios a los mismos, deberán actuar honesta, imparcial y profesionalmente, atendiendo a la situación personal y financiera y a las preferencias y objetivos de sus clientes, debiendo resaltar toda condición o característica de los contratos que no responda a dicho objetivo.
  > 2. Sin perjuicio de los criterios
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2012-9058
- **Reference answer:** Al conceder préstamos a clientes, las políticas de préstamo responsable aprobadas por el consejo obligan a actuar de forma imparcial y profesional atendiendo a la situación financiera y necesidades del solicitante para permitirle una decisión fundada. Si además el banco despliega un sistema de alto riesgo del anexo III punto 5 letra b) para evaluar solvencia crediticia, debe ejecutar previamente una evaluación de impacto en derechos fundamentales (describiendo procesos, colectivos afectados, supervisión humana y mecanismos de reclamación) y notificar el cuestionario a la autoridad de vigilancia del mercado.
- **Justificación:** Cruce BdE (CBE 5/2012) <-> UE (AI Act) sobre scoring crediticio sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.148 | Coseno smoke/e2e=0.562 | Coseno interno=0.619 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-018 · multi_norma · answer

- **Pregunta:** ¿Qué facultades tiene un ciudadano para conocer los datos declarados sobre sus créditos en la central de riesgos frente al derecho a recibir explicaciones cuando una decisión perjudicial se apoya en un algoritmo de alto riesgo?
- **Gold:** CBE 1/2026 · Norma 19 (`BDE_CIRCULAR_1_2026:norma-19`); RIA · Art. 86 (`AI_ACT:art-86`)
- **Extracto literal (≤ 600 car.):**
  > 1. Toda persona que se vea afectada por una decisión que el responsable del despliegue adopte basándose en los resultados de salida de un sistema de IA de alto riesgo que figure en el anexo III, con excepción de los sistemas enumerados en su punto 2, y que produzca efectos jurídicos o le afecte considerablemente del mismo modo, de manera que considere que tiene un efecto perjudicial para su salud, su seguridad o sus derechos fundamentales, tendrá derecho a obtener del responsable del despliegue explicaciones claras y significativas acerca del papel que el sistema de IA ha
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2026-22720
- **Reference answer:** Por la vía de la central de riesgos, todo titular puede acceder gratuitamente por sede electrónica o vía presencial o postal a sus informes de riesgos (agregado y desglosado por operación y entidad declarante) en un máximo de diez días hábiles, y las personas físicas pueden conocer los cesionarios de los últimos seis meses. Adicionalmente, cuando sufra una decisión perjudicial con efectos jurídicos basada en un sistema de IA de alto riesgo del anexo III, tiene derecho a obtener del responsable del despliegue explicaciones claras y significativas sobre el papel del modelo y los elementos principales de la decisión.
- **Justificación:** Cruce BdE (CBE 1/2026) <-> UE (AI Act) sobre derechos de acceso y explicación sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.119 | Coseno smoke/e2e=0.524 | Coseno interno=0.640 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-019 · multi_norma · answer

- **Pregunta:** ¿Cómo convergen la revisión periódica del informe anual de capital y las pruebas de resistencia en banca con la revisión anual y auditoría del marco de riesgo tecnológico?
- **Gold:** CBE 2/2016 · Norma 44 (`BDE_CIRCULAR_2_2016:norma-44`); DORA · Art. 6 (`DORA:art-6`)
- **Extracto literal (≤ 600 car.):**
  > 5. El marco de gestión del riesgo relacionado con las TIC se documentará y revisará al menos una vez al año, o periódicamente en el caso de las microempresas, así como cuando se produzcan incidentes graves relacionados con las TIC, y siguiendo las instrucciones de supervisión o conclusiones derivadas de los procesos pertinentes de prueba o auditoría de la resiliencia operativa digital. Se mejorará continuamente sobre la base de las enseñanzas derivadas de la aplicación y el seguimiento. Se presentará a la autoridad competente que lo solicite un informe sobre la revisión
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** En materia de solvencia, las entidades deben evaluar de forma permanente todos los riesgos relevantes, ejecutar pruebas de resistencia sobre escenarios adversos y resumir el proceso en un informe anual de autoevaluación de capital revisado internamente y remitido al supervisor antes del 30 de abril. De manera paralela, el marco de gestión del riesgo tecnológico debe documentarse, auditarse periódicamente por auditores internos independientes con seguimiento formal de hallazgos y revisarse al menos una vez al año o tras incidentes graves.
- **Justificación:** Cruce BdE (CBE 2/2016) <-> UE (DORA) sobre autoevaluación y revisión de riesgos sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.133 | Coseno smoke/e2e=0.498 | Coseno interno=0.662 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-020 · multi_norma · answer

- **Pregunta:** ¿Cómo se articulan la sujeción de los prestadores de servicios cripto a DORA y la notificación simplificada prevista en MiCA cuando quien presta dichos servicios ya es una entidad de crédito?
- **Gold:** DORA · Art. 2 (`DORA:art-2`); MiCA · Art. 60 (`MICA:art-60`)
- **Extracto literal (≤ 600 car.):**
  > 1. Una entidad de crédito podrá prestar servicios de criptoactivos si notifica a la autoridad competente del Estado miembro de origen, al menos 40 días hábiles antes de prestar dichos servicios por primera vez, la información a que se refiere el apartado 7.
  > 
  > 2. Un depositario central de valores, autorizado con arreglo al Reglamento (UE) n.o 909/2014 del Parlamento Europeo y del Consejo, únicamente podrá prestar servicios de custodia y administración de criptoactivos por cuenta de clientes si notifica a la autoridad competente del Estado miembro de origen, al menos 40 días
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** DORA incluye expresamente dentro de su ámbito de aplicación tanto a las entidades de crédito como a los proveedores de servicios de criptoactivos autorizados y emisores de fichas referenciadas a activos. Por su parte, MiCA exime de obtener una nueva autorización como CASP a las entidades de crédito que notifiquen a su supervisor al menos 40 días hábiles antes la documentación exigida —incluida la documentación técnica de sus sistemas TIC, seguridad y plan de continuidad—, sin tener que reenviar información idéntica ya aportada y actualizada.
- **Justificación:** Cruce DORA <-> MiCA sobre entidades de crédito prestando servicios cripto.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.118 | Coseno smoke/e2e=0.632 | Coseno interno=0.667 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-021 · multi_norma · answer

- **Pregunta:** ¿Qué obligaciones simplificadas de gobernanza, auditoría interna y separación de funciones aplican a las entidades financieras exentas del régimen general de gestión del riesgo TIC?
- **Gold:** DORA · Art. 16 (`DORA:art-16`); RTS DORA 2024/1774 · Art. 28 (`DORA_RTS_ICT_RISK:art-28`)
- **Extracto literal (≤ 600 car.):**
  > 4. Las entidades financieras a que se refiere el apartado 1 garantizarán una separación adecuada, así como la independencia, de las funciones de control y las funciones de auditoría interna.
  > 
  > 5. Las entidades financieras a que se refiere el apartado 1 garantizarán que su marco simplificado de gestión del riesgo relacionado con las TIC sea objeto de auditoría interna llevada a cabo por auditores, en consonancia con su plan de auditoría. Los auditores poseerán conocimientos, capacidades y pericia suficientes en materia de riesgo relacionado con las TIC y serán
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa
- **Reference answer:** Las empresas de servicios de inversión pequeñas y no interconectadas y determinadas entidades exentas aplican un marco simplificado en lugar de los artículos 5 a 15, manteniendo políticas documentadas, detección rápida, planes de continuidad con respaldos, pruebas periódicas y revisión tras incidentes graves. Su norma técnica precisa que el órgano de dirección debe aprobar y revisar al menos anualmente presupuesto, clasificación de activos y planes de continuidad, y garantizar la separación e independencia entre control y auditoría interna TIC.
- **Justificación:** Cruce DORA <-> RTS DORA 2024/1774 sobre marco simplificado sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.258 | Coseno smoke/e2e=0.595 | Coseno interno=0.625 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-022 · multi_norma · answer

- **Pregunta:** ¿Qué proyecciones financieras, escenarios de tensión y documentos acreditativos exige el RTS MiCA 2025/305 para comprobar las salvaguardias prudenciales de MiCA?
- **Gold:** MiCA · Art. 67 (`MICA:art-67`); RTS MiCA 2025/305 · Art. 3 (`MICA_RTS_CASP_AUTH:art-3`)
- **Extracto literal (≤ 600 car.):**
  > b) cálculos previstos y planes para determinar los fondos propios, incluidos:
  > i) cálculo previsto de las salvaguardias prudenciales del solicitante para los tres primeros ejercicios siguientes a la autorización;
  > ii) hipótesis de planificación, incluidos escenarios de tensión para la previsión a que se refiere el inciso i) y explicaciones de las cifras;
  > iii) número y tipo de clientes, volumen de órdenes y operaciones y volumen de criptoactivos en custodia previstos;
  > c) en el caso de las empresas u otras personas jurídicas que ya estén activas, cuando estén disponibles, los
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** MiCA fija como mínimo prudencial el mayor importe entre el capital del anexo IV y un cuarto de los gastos fijos del ejercicio previo, cubrible con fondos propios CET1 o póliza de seguro. Para acreditarlo en la solicitud, el RTS MiCA 2025/305 exige presentar el desglose del cálculo inicial, previsiones prudenciales a tres años con escenarios de tensión y volúmenes estimados, estados financieros auditados de los tres últimos años si existen, y prueba documental de los fondos propios o de la póliza de seguro suscrita.
- **Justificación:** Cruce MiCA <-> RTS MiCA 2025/305 sobre requisitos prudenciales.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.148 | Coseno smoke/e2e=0.503 | Coseno interno=0.742 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---
