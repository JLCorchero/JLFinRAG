# Hoja de revisión 03/08 — Dataset dorado FinRAG (12 casos)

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

### LK-025 · lookup · answer

- **Pregunta:** ¿Qué órgano debe aprobar el informe anual de autoevaluación del capital de una entidad de crédito y cuál es la fecha límite general para remitirlo al supervisor?
- **Gold:** CBE 2/2016 · Norma 44 (`BDE_CIRCULAR_2_2016:norma-44`)
- **Extracto literal (≤ 600 car.):**
  > 3. Las estrategias y procedimientos a que se refiere el apartado 1 de esta norma se resumirán, junto con las políticas y procedimientos previstos en la norma 28 referida al gobierno interno, en un informe anual de autoevaluación del capital, que será aprobado por el consejo de administración y se remitirá al Banco de España antes del 30 de abril del año siguiente a la fecha de referencia, o en un plazo inferior, cuando así lo establezca el Banco de España.
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** El informe anual de autoevaluación del capital, que resume las estrategias y procedimientos de evaluación permanente del capital junto con el gobierno interno, debe ser aprobado por el consejo de administración. Salvo que el Banco de España fije un plazo inferior, la entidad debe remitírselo antes del 30 de abril del año siguiente a la fecha de referencia.
- **Justificación:** Lookup sobre gobernanza y plazo del IAC en BDE_CIRCULAR_2_2016:norma-44 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.087 | Jaccard smoke/e2e=0.108 | Coseno smoke/e2e=0.569 | Coseno interno=0.629 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-026 · lookup · answer

- **Pregunta:** ¿Cada cuánto tiempo exige el RTS DORA 2024/1774 ejecutar exploraciones automatizadas de vulnerabilidades en activos críticos y qué debe vigilarse sobre librerías de código abierto?
- **Gold:** RTS DORA 2024/1774 · Art. 10 (`DORA_RTS_ICT_RISK:art-10`)
- **Extracto literal (≤ 600 car.):**
  > A efectos de la letra b), las entidades financieras llevarán a cabo las exploraciones y evaluaciones automatizadas de vulnerabilidad al menos semanalmente en el caso de los activos de TIC que sustenten funciones esenciales o importantes.
  > A efectos de la letra c), las entidades financieras solicitarán a los proveedores terceros de servicios de TIC que investiguen las vulnerabilidades pertinentes, determinen las causas subyacentes y apliquen las medidas de mitigación adecuadas.
  > A efectos de la letra d), las entidades financieras, en su caso en colaboración con el proveedor
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj/spa
- **Reference answer:** El RTS DORA 2024/1774 exige realizar exploraciones y evaluaciones automatizadas de vulnerabilidades al menos semanalmente para los activos TIC que sustentan funciones esenciales o importantes. Además, obliga a hacer un seguimiento de la versión y posibles actualizaciones de las bibliotecas de terceros —incluidas las de código abierto— empleadas en dichos servicios críticos, y en la medida de lo posible en componentes off-the-shelf no críticos.
- **Justificación:** Evalúa frecuencia semanal y control de librerías open-source en DORA_RTS_ICT_RISK:art-10 (nombra RTS).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.200 | Coseno smoke/e2e=0.631 | Coseno interno=0.621 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-027 · lookup · answer

- **Pregunta:** ¿Con qué periodicidad mínima han de revisarse los permisos de acceso en sistemas que soportan funciones críticas frente al resto y cuándo deben retirarse tras una baja laboral?
- **Gold:** RTS DORA 2024/1774 · Art. 21 (`DORA_RTS_ICT_RISK:art-21`)
- **Extracto literal (≤ 600 car.):**
  > iii) retirada de los derechos de acceso sin demora indebida al término de la relación laboral o cuando el acceso ya no sea necesario,
  > iv) actualización de los derechos de acceso cuando se requiera introducir cambios y al menos una vez al año para todos los sistemas de TIC que no sustenten funciones esenciales o importantes y al menos cada seis meses para los sistemas de TIC que sustenten funciones esenciales o importantes;
  > f) métodos de autenticación, incluidos todos los aspectos siguientes:
  > i) el uso de métodos de autenticación que sean acordes con la clasificación
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj/spa
- **Reference answer:** Los derechos de acceso deben actualizarse cuando haya cambios y revisarse al menos cada seis meses en los sistemas de TIC que sustentan funciones esenciales o importantes, frente a al menos una vez al año en los restantes sistemas. Al finalizar la relación laboral o cuando el acceso deje de ser necesario, la retirada de permisos debe efectuarse sin demora indebida.
- **Justificación:** Lookup sobre revisión semestral/anual de accesos y offboarding en DORA_RTS_ICT_RISK:art-21 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.156 | Coseno smoke/e2e=0.558 | Coseno interno=0.642 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK

---

### LK-028 · lookup · answer

- **Pregunta:** ¿Qué hipótesis de fallo de proveedores externos y qué participantes adicionales en infraestructuras del mercado exige cubrir las pruebas de continuidad operativa?
- **Gold:** RTS DORA 2024/1774 · Art. 25 (`DORA_RTS_ICT_RISK:art-25`)
- **Extracto literal (≤ 600 car.):**
  > A efectos de la letra b), las entidades financieras tomarán debidamente en consideración los escenarios vinculados a la insolvencia u otros fallos de los proveedores terceros de servicios de TIC o vinculados a riesgos políticos en los países o territorios de tales proveedores, en su caso.
  > A efectos de la letra c), las pruebas verificarán si al menos las funciones esenciales o importantes pueden desempeñarse adecuadamente durante un período de tiempo suficiente y si es posible restablecer el funcionamiento normal.
  > 3. Además de los requisitos a que se refiere el apartado 2,
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj/spa
- **Reference answer:** Las pruebas de continuidad deben contemplar escenarios vinculados a la insolvencia o fallos de proveedores terceros de servicios TIC y a riesgos políticos en sus países o territorios, además de verificar que las funciones críticas puedan sostenerse durante suficiente tiempo tras conmutar a sistemas redundantes. Adicionalmente, las entidades de contrapartida central deben asociar a miembros compensadores y proveedores externos, y los depositarios centrales de valores a usuarios, prestadores esenciales e infraestructuras interdependientes.
- **Justificación:** Evalúa escenarios de terceros e infraestructuras en DORA_RTS_ICT_RISK:art-25 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.185 | Coseno smoke/e2e=0.578 | Coseno interno=0.633 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-029 · lookup · answer

- **Pregunta:** ¿Qué supuestos de contingencia, incluida la pérdida de personal clave, debe detallar la estrategia de continuidad en el expediente del RTS MiCA 2025/305?
- **Gold:** RTS MiCA 2025/305 · Art. 5 (`MICA_RTS_CASP_AUTH:art-5`)
- **Extracto literal (≤ 600 car.):**
  > 2. La descripción a que se refiere el apartado 1 incluirá lo siguiente:
  > a) información detallada que demuestre que la estrategia de continuidad de la actividad es adecuada y que se han establecido disposiciones para mantener y someter a prueba periódicamente dicha estrategia;
  > b) con respecto a las funciones esenciales o importantes sustentadas por proveedores terceros de servicios, información sobre cómo se garantiza la continuidad de la actividad si la calidad de la prestación de dichas funciones se deteriora hasta un nivel inaceptable o se suspende la prestación;
  > c)
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2025/305/oj/spa
- **Reference answer:** El RTS MiCA 2025/305 exige demostrar que la estrategia de continuidad es adecuada y se somete a pruebas periódicas, explicar cómo se mantendrán los servicios si se deteriora o interrumpe la prestación de funciones esenciales por terceros proveedores, y detallar cómo se garantiza la continuidad ante el fallecimiento de una persona clave y frente a riesgos políticos en el territorio del prestador.
- **Justificación:** Lookup sobre estrategia de continuidad del solicitante CASP en MICA_RTS_CASP_AUTH:art-5 (nombra RTS).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.125 | Coseno smoke/e2e=0.473 | Coseno interno=0.677 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-030 · lookup · answer

- **Pregunta:** ¿En qué plazo máximo deben depositarse en un banco central o entidad de crédito los fondos de clientes recibidos por un candidato a custodio de criptoactivos y qué detalle exige sobre cuentas ómnibus?
- **Gold:** RTS MiCA 2025/305 · Art. 10 (`MICA_RTS_CASP_AUTH:art-10`)
- **Extracto literal (≤ 600 car.):**
  > d) una descripción del procedimiento que garantice que los fondos de los clientes, distintos de las fichas de dinero electrónico, se depositan en un banco central o una entidad de crédito antes del final del día hábil siguiente al día en que se reciben y se mantienen en una cuenta distinta de cualquier cuenta utilizada para mantener fondos pertenecientes al solicitante;
  > e) cuando el solicitante no tenga intención de depositar fondos en el banco central pertinente, qué factores tiene en cuenta para seleccionar a las entidades de crédito en las que depositar los fondos de
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2025/305/oj/spa
- **Reference answer:** Los fondos de clientes distintos de fichas de dinero electrónico deben depositarse en un banco central o en una entidad de crédito antes del final del día hábil siguiente a su recepción, en una cuenta separada de las del propio solicitante. Respecto a las cuentas ómnibus que agrupen criptoactivos de varios clientes, debe detallarse cómo se segregan internamente los saldos de cada cliente, junto con la protección y aprobación multifirma de claves criptográficas.
- **Justificación:** Evalúa D+1 bancario y cuentas ómnibus en MICA_RTS_CASP_AUTH:art-10 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.035 | Jaccard smoke/e2e=0.219 | Coseno smoke/e2e=0.758 | Coseno interno=0.704 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-031 · lookup · answer

- **Pregunta:** ¿Desde qué instante se computa la duración de un incidente tecnológico y cómo se mide la interrupción del servicio si persisten retrasos tras recuperar la operativa?
- **Gold:** RTS DORA 2024/1772 · Art. 3 (`DORA_RTS_INCIDENTS:art-3`)
- **Extracto literal (≤ 600 car.):**
  > Cuando las entidades financieras no puedan determinar el momento en que se haya producido el incidente, medirán la duración del incidente desde el momento en que se detectase. Cuando las entidades financieras tengan conocimiento de que el incidente se ha producido antes de su detección, medirán la duración desde el momento en que se registre el incidente en registros de redes o sistemas o en otras fuentes de datos.
  > Cuando las entidades financieras aún no sepan cuándo se resolverá el incidente o no puedan verificar los datos en los registros o en otras fuentes de datos,
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1772/oj/spa
- **Reference answer:** La duración del incidente se mide desde que se produce hasta que se resuelve; si no puede determinarse el inicio, se cuenta desde la detección, o desde su constancia en registros de red o sistemas si ocurrió antes de detectarse. Por su parte, la interrupción del servicio corre desde la indisponibilidad total o parcial hasta restablecer el nivel de servicio previo, pero si tras reanudarse la operativa subsisten retrasos, la interrupción se computa desde el inicio hasta que el servicio retrasado se preste por completo.
- **Justificación:** Lookup sobre cómputo de duración e interrupción en DORA_RTS_INCIDENTS:art-3 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.179 | Coseno smoke/e2e=0.574 | Coseno interno=0.626 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-032 · lookup · answer

- **Pregunta:** ¿Qué costes quedan excluidos al sumar el impacto económico de un incidente según el RTS DORA 2024/1772 y cómo se tratan las recuperaciones financieras?
- **Gold:** RTS DORA 2024/1772 · Art. 7 (`DORA_RTS_INCIDENTS:art-7`)
- **Extracto literal (≤ 600 car.):**
  > 2. Los costes y pérdidas a que se refiere el apartado 1 no incluirán los costes necesarios para el funcionamiento diario de la empresa, en particular:
  > a) los costes de mantenimiento general de las infraestructuras, los equipos, el hardware y el software, así como los costes de actualización de las competencias del personal;
  > b) los costes internos o externos dedicados a mejorar la actividad después del incidente, incluidas las actualizaciones, las mejoras y las iniciativas relacionadas con la evaluación de riesgos;
  > c) las primas de seguros.
  > 3. Las entidades financieras
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1772/oj/spa
- **Reference answer:** El RTS DORA 2024/1772 ordena sumar los costes y pérdidas directos e indirectos (activos expropiados, sustitución de sistemas, horas extraordinarias, penalizaciones contractuales, indemnizaciones, lucro cesante, comunicación y asesoramiento forense o jurídico) sin descontar recuperaciones financieras. Quedan excluidos los gastos de mantenimiento general y formación rutinaria, las inversiones posteriores dedicadas a mejorar la actividad tras el incidente y las primas de seguros.
- **Justificación:** Evalúa cálculo económico y exclusiones en DORA_RTS_INCIDENTS:art-7 (nombra RTS).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.172 | Coseno smoke/e2e=0.550 | Coseno interno=0.553 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-033 · lookup · answer

- **Pregunta:** ¿Qué factores éticos, de jurisdicción extranjera y de evidencias de auditoría exige comprobar el RTS DORA 2024/1773 antes de seleccionar un proveedor tecnológico?
- **Gold:** RTS DORA 2024/1773 · Art. 6 (`DORA_RTS_ICT_CONTRACTS:art-6`)
- **Extracto literal (≤ 600 car.):**
  > d) está ubicado o procesa o almacena los datos en un tercer país y, en tal caso, si ello afecta a la magnitud de riesgos operativos o de reputación o al riesgo de verse afectado por medidas restrictivas, como embargos y sanciones, que puedan afectar a su capacidad para prestar los servicios de TIC o a la capacidad de la entidad financiera para recibir dichos servicios de TIC;
  > e) acepta los acuerdos contractuales que garanticen la posibilidad de que la propia entidad financiera, terceros designados y las autoridades competentes puedan llevar a cabo auditorías de dicho
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1773/oj/spa
- **Reference answer:** El RTS DORA 2024/1773 exige evaluar si el proveedor cuenta con reputación, recursos, seguridad y autorizaciones suficientes, su cadena de subcontratistas, si opera o almacena datos en terceros países expuestos a embargos o sanciones y si acepta derechos de auditoría in situ y principios éticos y laborales adecuados. Para alcanzar el nivel de garantía requerido, la política debe indicar qué combinación de auditorías propias o independientes, informes internos del proveedor y certificaciones de terceros se utilizará.
- **Justificación:** Evalúa diligencia debida previa en DORA_RTS_ICT_CONTRACTS:art-6 (nombra RTS).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.185 | Coseno smoke/e2e=0.607 | Coseno interno=0.746 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-034 · lookup · answer

- **Pregunta:** ¿Qué tres escenarios desencadenantes debe abordar el plan documentado de abandono de un contrato de servicios tecnológicos?
- **Gold:** RTS DORA 2024/1773 · Art. 10 (`DORA_RTS_ICT_CONTRACTS:art-10`)
- **Extracto literal (≤ 600 car.):**
  > Al establecer el plan de salida, se tendrán en cuenta los siguientes elementos:
  > a) las interrupciones imprevistas y persistentes del servicio;
  > b) la prestación inadecuada de servicios o la falta de prestación de servicios;
  > c) la extinción imprevista del acuerdo contractual.
  > 
  > El plan de salida será realista y viable, se basará en escenarios verosímiles y en hipótesis razonables, y tendrá un calendario de ejecución planificado compatible con las condiciones de salida y extinción establecidas en los acuerdos contractuales.
- **URL oficial:** https://eur-lex.europa.eu/eli/reg_del/2024/1773/oj/spa
- **Reference answer:** El plan de salida documentado, que debe revisarse y someterse a pruebas periódicas, tiene que contemplar tres supuestos: interrupciones imprevistas y persistentes del servicio, prestación inadecuada o falta de prestación de los servicios contratados, y extinción imprevista del acuerdo contractual. Además, debe ser viable con escenarios verosímiles y un calendario compatible con las cláusulas contractuales de salida.
- **Justificación:** Lookup sobre desencadenantes del plan de salida en DORA_RTS_ICT_CONTRACTS:art-10 sin nombrar la norma.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.115 | Coseno smoke/e2e=0.570 | Coseno interno=0.621 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-035 · lookup · answer

- **Pregunta:** ¿Qué requisitos acumulativos excluyen de declaración a la central de riesgos los micropréstamos al consumo y tarjetas de hogares según la Circular 1/2026?
- **Gold:** CBE 1/2026 · Norma 2 (`BDE_CIRCULAR_1_2026:norma-2`)
- **Extracto literal (≤ 600 car.):**
  > No obstante lo indicado en el párrafo anterior, no se declararán las operaciones cuando se trate de préstamos a plazo (siempre que su finalidad sea el consumo, su importe al inicio de la operación sea inferior a 1.000 euros y su plazo original sea igual o inferior a veinticuatro meses), factoring sin recurso, tarjetas de crédito, descubiertos o resto de préstamos a la vista, y, además, todos los titulares cumplan los siguientes criterios:
  > a) Pertenezcan al sector institucional hogares o sean sociedades no financieras, o instituciones sin fines de lucro al servicio de los
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2026-22720
- **Reference answer:** Según la Circular 1/2026, no se declaran préstamos al consumo a plazo inferiores a 1.000 euros con plazo original de hasta 24 meses, factoring sin recurso, tarjetas de crédito, descubiertos o préstamos a la vista cuando todos los titulares pertenezcan a hogares, sociedades no financieras o ISFLSH sin participación pública, no tengan otras operaciones declarables, su riesgo acumulado en la entidad sea inferior a 1.000 euros y carezcan de importes dudosos o en vigilancia especial iguales o superiores a 100 euros.
- **Justificación:** Evalúa exención de declaración a la CIR en BDE_CIRCULAR_1_2026:norma-2 (nombra CBE 1/2026).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.143 | Coseno smoke/e2e=0.500 | Coseno interno=0.595 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-036 · lookup · answer

- **Pregunta:** ¿En qué plazo máximo debe facilitar el Banco de España los informes de riesgos solicitados por un titular y qué dato adicional sobre cesionarios pueden pedir las personas físicas?
- **Gold:** CBE 1/2026 · Norma 19 (`BDE_CIRCULAR_1_2026:norma-19`)
- **Extracto literal (≤ 600 car.):**
  > Los datos solicitados serán suministrados por la CIR en el plazo máximo de diez días hábiles desde la recepción de la solicitud en el Banco de España.
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2026-22720
- **Reference answer:** La CIR debe entregar los datos solicitados en un plazo máximo de diez días hábiles desde que el Banco de España recibe la solicitud, aportando dos informes (uno agregado mensual y otro desglosado operación a operación con el nombre de cada entidad declarante). Además, las personas físicas pueden solicitar el nombre y dirección de los cesionarios a quienes la CIR haya comunicado sus datos en los últimos seis meses junto con la información cedida.
- **Justificación:** Lookup sobre plazo de entrega y cesionarios en BDE_CIRCULAR_1_2026:norma-19 sin nombrar CBE 1/2026.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.176 | Coseno smoke/e2e=0.566 | Coseno interno=0.596 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---
