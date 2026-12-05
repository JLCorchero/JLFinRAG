# Hoja de revisión 01/08 — Dataset dorado FinRAG (12 casos)

## Instrucciones para la revisión

Rellena la línea `DECISIÓN:`  al final de cada caso con una de estas tres opciones (sin dejarla vacía):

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

### LK-001 · lookup · answer

- **Pregunta:** ¿Qué responsabilidades indelegables asume el órgano de dirección respecto al presupuesto de formación tecnológica y la supervisión de proveedores externos?
- **Gold:** DORA · Art. 5 (`DORA:art-5`)
- **Extracto literal (≤ 600 car.):**
  > g) asignará y revisará periódicamente el presupuesto adecuado para satisfacer las necesidades de resiliencia operativa digital de la entidad financiera con respecto a todos los tipos de recursos, incluidos los programas de sensibilización en materia de seguridad de las TIC y las actividades de formación sobre resiliencia operativa digital pertinentes a que se refiere el artículo 13, apartado 6, y las capacidades en materia de TIC para todo el personal;
  > h) aprobará y revisará periódicamente la política de la entidad financiera sobre los acuerdos relativos al uso de
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** El órgano de dirección debe asignar y revisar periódicamente el presupuesto necesario para cubrir las necesidades de resiliencia operativa digital, incluidos los programas de sensibilización en seguridad y la formación en capacidades TIC de toda la plantilla. Además, las entidades que no sean microempresas deben crear un cargo o designar a un miembro de la alta dirección para supervisar el riesgo y la documentación de los acuerdos con proveedores terceros de servicios TIC.
- **Justificación:** Verifica obligaciones de gobierno corporativo de DORA:art-5 sin mencionar el reglamento.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.120 | Coseno smoke/e2e=0.549 | Coseno interno=0.625 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-002 · lookup · answer

- **Pregunta:** ¿Con qué periodicidad mínima deben ponerse a prueba los planes de continuidad operativa tecnológica y qué simulaciones obligatorias aplican a entidades medianas o grandes?
- **Gold:** DORA · Art. 11 (`DORA:art-11`)
- **Extracto literal (≤ 600 car.):**
  > 6. Como parte de su gestión global del riesgo relacionado con las TIC, las entidades financieras:
  > a) someterán a prueba los planes de continuidad de la actividad y los planes de respuesta y recuperación en materia de TIC en relación con los sistemas de TIC que sustenten todas las funciones al menos una vez al año, así como en caso de que se produzca cualquier cambio sustancial en los sistemas de TIC que sustenten funciones esenciales o importantes;
  > b) someterán a prueba los planes de comunicación en caso de crisis establecidos de conformidad con el artículo 14.
  > A efectos
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** Los planes de continuidad de la actividad y de respuesta y recuperación en materia de TIC deben probarse al menos una vez al año para todos los sistemas que sustentan funciones, así como tras cualquier cambio sustancial en sistemas críticos. En las entidades que no sean microempresas, estas pruebas deben incluir escenarios de ciberataques y conmutación entre la infraestructura primaria y los respaldos o instalaciones redundantes.
- **Justificación:** Evalúa frecuencia y alcance de pruebas de continuidad en DORA:art-11 sin citar la norma.
- **Anti-leakage:** 5-gramas=0.100 | Jaccard smoke/e2e=0.214 | Coseno smoke/e2e=0.580 | Coseno interno=0.665 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-003 · lookup · answer

- **Pregunta:** ¿Qué fases debe cubrir el circuito interno para tratar fallos tecnológicos desde las alertas iniciales hasta la rendición de cuentas ante la alta dirección?
- **Gold:** DORA · Art. 17 (`DORA:art-17`)
- **Extracto literal (≤ 600 car.):**
  > 3. El proceso de gestión de incidentes relacionados con las TIC mencionado en el apartado 1:
  > a) establecerá indicadores de alerta temprana;
  > b) establecerá procedimientos para identificar, rastrear, registrar, categorizar y clasificar los incidentes relacionados con las TIC en función de su prioridad y gravedad y en función del carácter esencial de los servicios perjudicados, conforme a los criterios establecidos en el artículo 18, apartado 1;
  > c) asignará funciones y responsabilidades que deban activarse para los diferentes tipos y escenarios de incidentes relacionados con
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** El proceso de gestión de incidentes TIC debe establecer indicadores de alerta temprana, procedimientos de identificación, registro y clasificación por prioridad y gravedad, y asignación clara de responsabilidades por escenario. También debe garantizar el escalado de los incidentes graves a los altos directivos y al órgano de dirección, detallando impacto, respuesta y controles adicionales, junto con procedimientos de mitigación y restablecimiento.
- **Justificación:** Lookup sobre el proceso integral de gestión de incidentes en DORA:art-17 sin nombrar DORA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.091 | Coseno smoke/e2e=0.552 | Coseno interno=0.624 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-004 · lookup · answer

- **Pregunta:** ¿Qué tres entregas documentales exige DORA ante un fallo tecnológico grave y en qué supuestos debe avisarse a los clientes?
- **Gold:** DORA · Art. 19 (`DORA:art-19`)
- **Extracto literal (≤ 600 car.):**
  > 3. Cuando se produzca un incidente grave relacionado con las TIC y tenga consecuencias para los intereses financieros de los clientes, las entidades financieras informarán sin demora indebida de dicho incidente tan pronto como tengan conocimiento del mismo, a sus clientes y les comunicarán todas las medidas que se hayan adoptado para mitigar sus efectos adversos.
  > En caso de ciberamenaza importante, las entidades financieras informarán, cuando proceda, a aquellos de sus clientes que pudieran verse afectados de cualquier medida de protección adecuada que estos consideren
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** Ante un incidente grave, DORA obliga a remitir a la autoridad competente una notificación inicial, un informe intermedio cuando cambie sustancialmente la situación o gestión del incidente y un informe final tras concluir el análisis de causa raíz con cifras reales. Asimismo, si el incidente grave perjudica los intereses financieros de los clientes, la entidad debe informarles sin demora indebida sobre el suceso y las medidas de mitigación adoptadas.
- **Justificación:** Evalúa reporte escalonado y comunicación a clientes en DORA:art-19 (nombra DORA).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.200 | Coseno smoke/e2e=0.746 | Coseno interno=0.719 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-005 · lookup · answer

- **Pregunta:** ¿Cada cuántos años deben ejecutarse pruebas avanzadas de penetración guiadas por amenazas y qué restricción sobre auditores internos o externos afecta a los bancos significativos?
- **Gold:** DORA · Art. 26 (`DORA:art-26`)
- **Extracto literal (≤ 600 car.):**
  > 1. Las entidades financieras distintas de las contempladas en el artículo 16, apartado 1, párrafo primero, y distintas de microempresas, determinadas de conformidad con el apartado 8, párrafo tercero, del presente artículo, llevarán a cabo al menos cada tres años pruebas avanzadas consistentes en pruebas de penetración basadas en amenazas. A partir del perfil de riesgo de la entidad financiera y teniendo en cuenta las circunstancias operativas, la autoridad competente podrá, en caso necesario, solicitar a la entidad financiera que reduzca o aumente esta frecuencia.
  >
  > 2. 
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** Las entidades financieras obligadas deben realizar pruebas avanzadas de penetración basadas en amenazas (TLPT) sobre sistemas de producción de funciones esenciales al menos cada tres años, salvo ajuste de frecuencia por el supervisor. Aunque otras entidades pueden alternar probadores internos contratando externos cada tres pruebas, las entidades de crédito significativas solo pueden recurrir a probadores externos.
- **Justificación:** Verifica periodicidad de TLPT y regla de probadores externos para bancos significativos en DORA:art-26.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.233 | Coseno smoke/e2e=0.542 | Coseno interno=0.662 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-006 · lookup · answer

- **Pregunta:** ¿Qué deberes de inventario anual, diligencia previa y planes de salida rigen al externalizar servicios tecnológicos con terceros?
- **Gold:** DORA · Art. 28 (`DORA:art-28`)
- **Extracto literal (≤ 600 car.):**
  > 3. Como parte de su marco de gestión del riesgo relacionado con las TIC, las entidades financieras mantendrán y actualizarán a nivel de la entidad, y a nivel subconsolidado y consolidado, un registro de información en relación con todos los acuerdos contractuales sobre el uso de servicios de TIC prestados por proveedores terceros de servicios de TIC.
  > Los acuerdos contractuales a que se refiere el párrafo primero se documentarán adecuadamente, distinguiendo entre los que comprendan servicios de TIC que sustentan funciones esenciales o importantes y los que no.
  > Las entidades
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** Las entidades deben mantener actualizado un registro de todos los acuerdos contractuales de servicios TIC, diferenciando funciones esenciales o importantes, y comunicar anualmente a la autoridad competente el número de nuevos contratos, categorías de proveedores y servicios prestados. Antes de contratar deben evaluar criticidad, riesgos de concentración, diligencia debida y conflictos de intereses, y para funciones esenciales han de documentar y probar estrategias de salida viables.
- **Justificación:** Cubre principios de riesgo de terceros en DORA:art-28 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.120 | Coseno smoke/e2e=0.615 | Coseno interno=0.625 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-007 · lookup · answer

- **Pregunta:** ¿Qué garantías sobre ubicación de tratamiento de datos, devolución por insolvencia y asistencia ante fallos debe contener un contrato TIC según DORA?
- **Gold:** DORA · Art. 30 (`DORA:art-30`)
- **Extracto literal (≤ 600 car.):**
  > b) los lugares, en concreto, las regiones o países, en los que deberán proporcionarse las funciones y los servicios de TIC contratados o subcontratados y en los que deberán tratarse los datos, incluido el lugar de almacenamiento, y el requisito de que el proveedor tercero de servicios de TIC notifique por adelantado a la entidad financiera cualquier cambio previsto de dichos lugares;
  > c) disposiciones sobre disponibilidad, autenticidad, integridad y confidencialidad en relación con la protección de los datos, incluidos los datos personales;
  > d) disposiciones sobre las
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/spa)
- **Reference answer:** Según DORA, todo contrato de servicios TIC debe especificar las regiones o países donde se prestarán los servicios y se tratarán o almacenarán los datos, con preaviso obligatorio ante cambios. Además, debe garantizar el acceso, recuperación y devolución de datos en formato accesible en caso de insolvencia, resolución o extinción contractual, así como la asistencia del proveedor ante incidentes TIC sin coste adicional o a coste prefijado.
- **Justificación:** Lookup sobre cláusulas contractuales mínimas en DORA:art-30 (nombra DORA).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.188 | Coseno smoke/e2e=0.766 | Coseno interno=0.714 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-008 · lookup · answer

- **Pregunta:** ¿De cuántos días naturales dispone un comprador minorista para desistir de la adquisición de criptoactivos y cuándo decae esa facultad?
- **Gold:** MiCA · Art. 13 (`MICA:art-13`)
- **Extracto literal (≤ 600 car.):**
  > Los titulares minoristas dispondrán de un plazo de 14 días naturales para desistir de su compromiso de compra de los criptoactivos distintos de fichas referenciadas a activos y fichas de dinero electrónico sin incurrir en comisiones ni coste alguno y sin estar obligados a aducir razones. El plazo de desistimiento empezará a contar desde el día en que el titular minorista se comprometa a adquirir los criptoactivos.
  >
  > 2. Todo pago recibido de un titular minorista, incluidos los posibles gastos cobrados, se reembolsará sin demora indebida y en cualquier caso a más tardar 14
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa)
- **Reference answer:** Los titulares minoristas que adquieran criptoactivos distintos de fichas referenciadas a activos o de dinero electrónico cuentan con 14 días naturales desde su compromiso de compra para desistir sin costes ni necesidad de justificación, debiendo reembolsarse el pago en un máximo de 14 días. Este derecho no se aplica si los criptoactivos ya estaban admitidos a negociación antes de la compra ni una vez concluido el plazo de suscripción de la oferta pública.
- **Justificación:** Lookup sobre plazo y excepciones del derecho de desistimiento en MICA:art-13 sin nombrar MiCA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.115 | Coseno smoke/e2e=0.620 | Coseno interno=0.662 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN: OK

---

### LK-009 · lookup · answer

- **Pregunta:** ¿Qué límite cuantitativo exime de autorización previa a un emisor de fichas referenciadas a activos en MiCA y qué requisito documental persiste?
- **Gold:** MiCA · Art. 16 (`MICA:art-16`)
- **Extracto literal (≤ 600 car.):**
  > 2. El apartado 1 no se aplicará cuando:
  > a) en un período de 12 meses, calculado al final de cada día natural, el valor medio de la ficha referenciada a activos en circulación emitida por un emisor nunca exceda 5 000 000 EUR o el importe equivalente en otra moneda oficial, y el emisor no esté vinculado a una red de otros emisores eximidos, o
  > b) la oferta pública de la ficha referenciada a activos se dirija exclusivamente a inversores cualificados y solo estos puedan ser titulares de la ficha.
  > Cuando el presente apartado sea de aplicación, los emisores de fichas
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa)
- **Reference answer:** En MiCA, no se exige autorización previa cuando el valor medio de la ficha referenciada a activos en circulación durante un período de 12 meses nunca supere los 5 000 000 EUR (sin vínculos con una red de emisores eximidos), ni cuando la oferta se restrinja exclusivamente a inversores cualificados. Incluso bajo esta exención, el emisor debe elaborar el libro blanco de criptoactivos y notificarlo a la autoridad competente de su Estado miembro de origen.
- **Justificación:** Evalúa umbrales de exención para emisores de ART en MICA:art-16 (nombra MiCA).
- **Anti-leakage:** 5-gramas=0.056 | Jaccard smoke/e2e=0.143 | Coseno smoke/e2e=0.582 | Coseno interno=0.675 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-010 · lookup · answer

- **Pregunta:** ¿Qué proporción mínima en depósitos bancarios y qué periodicidad de auditoría independiente impone MiCA a la reserva de activos?
- **Gold:** MiCA · Art. 36 (`MICA:art-36`)
- **Extracto literal (≤ 600 car.):**
  > d) los importes mínimos en cada moneda oficial referenciada que deben mantenerse como depósitos en entidades de crédito, que no podrán ser inferiores al 30 % del importe referenciado en cada moneda oficial.
  > A efectos del párrafo segundo, letras a), b) y c), la ABE tendrá en cuenta, entre otros, los umbrales pertinentes establecidos en el artículo 52 de la Directiva 2009/65/CE.
  > La ABE presentará a la Comisión los proyectos de normas técnicas de regulación a que se refiere el párrafo primero a más tardar el 30 de junio de 2024.
  > Se delegan en la Comisión los poderes para
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa)
- **Reference answer:** MiCA exige que el emisor mantenga en todo momento una reserva de activos separada jurídica y operativamente de su patrimonio, con al menos el 30 % del importe referenciado en cada moneda oficial depositado en entidades de crédito. Asimismo, el emisor debe encargar cada seis meses una auditoría independiente de la reserva y notificar sus resultados sin demora al supervisor en un máximo de seis semanas desde la valoración.
- **Justificación:** Lookup sobre composición líquida y auditoría semestral de reservas en MICA:art-36 (nombra MiCA).
- **Anti-leakage:** 5-gramas=0.067 | Jaccard smoke/e2e=0.154 | Coseno smoke/e2e=0.522 | Coseno interno=0.675 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-011 · lookup · answer

- **Pregunta:** ¿Cómo se liquida el reembolso de un token vinculado a activos y está permitido cobrar comisiones por reembolsarlo?
- **Gold:** MiCA · Art. 39 (`MICA:art-39`)
- **Extracto literal (≤ 600 car.):**
  > 2. Previa solicitud del titular de una ficha referenciada a activos, el emisor de tal ficha debe efectuar el reembolso bien pagando en fondos distintos de dinero electrónico un importe equivalente al valor de mercado de los activos referenciados por dicha ficha referenciada a activos, bien entregando los activos referenciados por la ficha. Los emisores establecerán una política sobre dicho derecho de reembolso permanente que disponga lo siguiente:
  > a) las condiciones, incluidos los umbrales, los períodos y los plazos, para el ejercicio de dicho derecho de reembolso por
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa)
- **Reference answer:** Los titulares tienen un derecho permanente de reembolso, que el emisor debe atender pagando en fondos distintos de dinero electrónico por el valor de mercado de los activos referenciados o entregando dichos activos, garantizando el pago en la misma moneda oficial aceptada en la venta. Salvo las medidas excepcionales de recuperación previstas en el artículo 46, el reembolso no puede quedar sujeto a comisión alguna.
- **Justificación:** Verifica condiciones y gratuidad del reembolso de ART en MICA:art-39 sin nombrar MiCA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.120 | Coseno smoke/e2e=0.550 | Coseno interno=0.599 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-012 · lookup · answer

- **Pregunta:** ¿Está permitido remunerar al tenedor de una ficha referenciada a activos con intereses o descuentos ligados al plazo de mantenimiento?
- **Gold:** MiCA · Art. 40 (`MICA:art-40`)
- **Extracto literal (≤ 600 car.):**
  > 1. Los emisores de fichas referenciadas a activos no concederán intereses en relación con las fichas referenciadas a activos.
  > 2. Los proveedores de servicios de criptoactivos no concederán intereses cuando presten servicios de criptoactivos relacionados con fichas referenciadas a activos.
  > 3. A efectos de los apartados 1 y 2, toda remuneración o cualquier otro beneficio relacionado con el tiempo durante el cual un titular de fichas referenciadas a activos mantenga tales fichas se asimilará a intereses. Se incluye en este sentido toda compensación neta o descuento con
- **URL oficial:** [https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa](https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa)
- **Reference answer:** No está permitido: tanto los emisores de fichas referenciadas a activos como los proveedores de servicios de criptoactivos tienen prohibido conceder intereses sobre estas fichas. La prohibición abarca cualquier remuneración, compensación neta o descuento con efecto equivalente vinculado al tiempo durante el cual el titular mantenga la ficha, ya proceda del emisor o de un tercero.
- **Justificación:** Lookup sobre prohibición de devengo de intereses en MICA:art-40 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.065 | Coseno smoke/e2e=0.533 | Coseno interno=0.643 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---