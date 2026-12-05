# Hoja de revisión 02/08 — Dataset dorado FinRAG (12 casos)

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

### LK-013 · lookup · answer

- **Pregunta:** ¿Con qué criterio se fija el colchón prudencial mínimo de un prestador de servicios de criptoactivos y qué condiciones debe cumplir su póliza de seguro si sustituye al capital?
- **Gold:** MiCA · Art. 67 (`MICA:art-67`)
- **Extracto literal (≤ 600 car.):**
  > 1. Los proveedores de servicios de criptoactivos dispondrán en todo momento de salvaguardias prudenciales iguales, como mínimo, al importe más elevado de los siguientes:
  > a) el importe de los requisitos mínimos permanentes de capital indicado en el anexo IV, en función del tipo de servicios de criptoactivos prestados;
  > b) una cuarta parte de los gastos fijos generales del año anterior, revisados anualmente.
  > 
  > 2. Cuando el período de actividad de un proveedor de servicios de criptoactivos sea inferior a un año, contado desde la fecha en que comenzara a prestar servicios,
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** Las salvaguardias prudenciales deben alcanzar al menos el mayor importe entre el capital mínimo permanente del anexo IV y una cuarta parte de los gastos fijos generales del ejercicio anterior. Pueden cubrirse con capital de nivel 1 ordinario, con una póliza de seguro o garantía comparable, o combinando ambos; si se opta por seguro, debe publicarse en la web, contratarse con un tercero autorizado por al menos un año con preaviso de cancelación de 90 días y cubrir fallos operativos, negligencia grave y responsabilidad de custodia.
- **Justificación:** Evalúa cálculo prudencial y requisitos de póliza en MICA:art-67 sin nombrar MiCA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.108 | Coseno smoke/e2e=0.669 | Coseno interno=0.647 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-014 · lookup · answer

- **Pregunta:** ¿Hasta qué límite responde el custodio por la pérdida de criptoactivos de clientes y qué efecto tiene su segregación patrimonial en caso de concurso?
- **Gold:** MiCA · Art. 75 (`MICA:art-75`)
- **Extracto literal (≤ 600 car.):**
  > 7. Los proveedores de servicios de criptoactivos que presten servicios de custodia y administración de criptoactivos por cuenta de clientes separarán las participaciones de criptoactivos por cuenta de sus clientes de sus propias participaciones y garantizarán que los medios de acceso a los criptoactivos de sus clientes se identifiquen claramente como tales. Dichos proveedores velarán por que, en el registro distribuido, los criptoactivos de sus clientes se mantengan separados de sus propios criptoactivos.
  > Los criptoactivos mantenidos en custodia estarán separados
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2023/1114/oj/spa
- **Reference answer:** Los criptoactivos custodiados deben separarse jurídica y funcionalmente del patrimonio del proveedor, así como en el registro distribuido, impidiendo que sus acreedores reclamen sobre ellos en caso de insolvencia. El custodio responde frente a los clientes por la pérdida de criptoactivos o claves debida a incidentes que le sean atribuibles, aunque su responsabilidad se limita al valor de mercado del activo en el momento de la pérdida.
- **Justificación:** Lookup sobre segregación concursal y tope de responsabilidad en MICA:art-75 sin nombrar MiCA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.143 | Coseno smoke/e2e=0.747 | Coseno interno=0.704 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-015 · lookup · answer

- **Pregunta:** ¿Qué usos de inteligencia artificial veta expresamente el Reglamento de IA en materia de técnicas subliminales, puntuación ciudadana e inferencia emocional laboral?
- **Gold:** RIA · Art. 5 (`AI_ACT:art-5`)
- **Extracto literal (≤ 600 car.):**
  > c) la introducción en el mercado, la puesta en servicio o la utilización de sistemas de IA para evaluar o clasificar a personas físicas o a colectivos de personas durante un período determinado de tiempo atendiendo a su comportamiento social o a características personales o de su personalidad conocidas, inferidas o predichas, de forma que la puntuación ciudadana resultante provoque una o varias de las situaciones siguientes:
  > i) un trato perjudicial o desfavorable hacia determinadas personas físicas o colectivos de personas en contextos sociales que no guarden relación con
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** El Reglamento de IA prohíbe sistemas que empleen técnicas subliminales o manipuladoras que causen perjuicios considerables, la explotación de vulnerabilidades por edad, discapacidad o situación socioeconómica, y la puntuación ciudadana que genere trato perjudicial desproporcionado o fuera de contexto. También veta la extracción no selectiva de imágenes faciales de internet o CCTV, la categorización biométrica para inferir atributos sensibles y la inferencia de emociones en el trabajo o centros educativos salvo motivos médicos o de seguridad.
- **Justificación:** Evalúa prácticas prohibidas en AI_ACT:art-5 (nombra RIA).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.207 | Coseno smoke/e2e=0.610 | Coseno interno=0.618 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-016 · lookup · answer

- **Pregunta:** ¿Qué etapas integran el sistema continuo de gestión de riesgos de un modelo algorítmico de alto riesgo y cuándo deben efectuarse sus pruebas?
- **Gold:** RIA · Art. 9 (`AI_ACT:art-9`)
- **Extracto literal (≤ 600 car.):**
  > 2. El sistema de gestión de riesgos se entenderá como un proceso iterativo continuo planificado y ejecutado durante todo el ciclo de vida de un sistema de IA de alto riesgo, que requerirá revisiones y actualizaciones sistemáticas periódicas. Constará de las siguientes etapas:
  > a) la determinación y el análisis de los riesgos conocidos y previsibles que el sistema de IA de alto riesgo pueda plantear para la salud, la seguridad o los derechos fundamentales cuando el sistema de IA de alto riesgo se utilice de conformidad con su finalidad prevista;
  > b) la estimación y la
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Debe operar como un proceso iterativo durante todo el ciclo de vida del sistema, abarcando la identificación de riesgos previsibles para la salud, seguridad o derechos fundamentales, la evaluación de riesgos por uso previsto o indebido previsible, el análisis de datos poscomercialización y la adopción de medidas de mitigación. Las pruebas deben ejecutarse a lo largo del desarrollo y siempre antes de introducir el sistema en el mercado o ponerlo en servicio, con parámetros y umbrales probabilísticos predefinidos.
- **Justificación:** Lookup sobre sistema iterativo de gestión de riesgos en AI_ACT:art-9 sin nombrar el RIA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.194 | Coseno smoke/e2e=0.532 | Coseno interno=0.680 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-017 · lookup · answer

- **Pregunta:** ¿Qué capacidades operativas debe ofrecer el Reglamento de IA al supervisor humano para contrarrestar el sesgo de automatización e interrumpir un sistema de alto riesgo?
- **Gold:** RIA · Art. 14 (`AI_ACT:art-14`)
- **Extracto literal (≤ 600 car.):**
  > 4. A efectos de la puesta en práctica de lo dispuesto en los apartados 1, 2 y 3, el sistema de IA de alto riesgo se ofrecerá al responsable del despliegue de tal modo que las personas físicas a quienes se encomiende la supervisión humana puedan, según proceda y de manera proporcionada a:
  > a) entender adecuadamente las capacidades y limitaciones pertinentes del sistema de IA de alto riesgo y poder vigilar debidamente su funcionamiento, por ejemplo, con vistas a detectar y resolver anomalías, problemas de funcionamiento y comportamientos inesperados;
  > b) ser conscientes de la
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** El Reglamento de IA exige herramientas de interfaz humano-máquina que permitan a las personas encargadas comprender capacidades y limitaciones, vigilar anomalías y ser conscientes del sesgo de automatización al apoyarse en recomendaciones del sistema. Asimismo, deben poder interpretar correctamente las salidas, decidir no usar el sistema o revertir sus resultados en cualquier caso concreto e interrumpirlo de forma segura mediante un botón de parada o procedimiento equivalente.
- **Justificación:** Evalúa controles de supervisión humana en AI_ACT:art-14 (nombra RIA).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.125 | Coseno smoke/e2e=0.644 | Coseno interno=0.649 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-018 · lookup · answer

- **Pregunta:** ¿Qué entidades privadas financieras deben ejecutar una evaluación de impacto en derechos fundamentales antes de desplegar un sistema algorítmico de alto riesgo y qué contenido mínimo abarca?
- **Gold:** RIA · Art. 27 (`AI_ACT:art-27`)
- **Extracto literal (≤ 600 car.):**
  > 1. Antes de desplegar uno de los sistemas de IA de alto riesgo a que se refiere el artículo 6, apartado 2, con excepción de los sistemas de IA de alto riesgo destinados a ser utilizados en el ámbito enumerado en el anexo III, punto 2, los responsables del despliegue que sean organismos de Derecho público, o entidades privadas que prestan servicios públicos, y los responsable del despliegue de sistemas de IA de alto riesgo a que se refiere el anexo III, punto 5, letras b) y c), llevarán a cabo una evaluación del impacto que la utilización de dichos sistemas puede tener en
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Deben realizarla, antes del primer despliegue, los responsables del despliegue de sistemas de alto riesgo del anexo III punto 5 letras b) y c) (evaluación de solvencia crediticia y seguros de vida/salud), además de organismos públicos y entidades privadas que presten servicios públicos. La evaluación describe los procesos y duración de uso, categorías de afectados, riesgos específicos, medidas de supervisión humana y gobernanza o reclamación ante riesgos materializados, debiendo notificarse sus resultados a la autoridad de vigilancia del mercado.
- **Justificación:** Lookup sobre evaluación de impacto en derechos fundamentales en AI_ACT:art-27 sin nombrar RIA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.125 | Coseno smoke/e2e=0.622 | Coseno interno=0.699 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-019 · lookup · answer

- **Pregunta:** ¿Qué obligaciones de marcado automático y aviso al público rigen cuando una herramienta genera textos, voces o piezas visuales sintéticas?
- **Gold:** RIA · Art. 50 (`AI_ACT:art-50`)
- **Extracto literal (≤ 600 car.):**
  > 2. Los proveedores de sistemas de IA, entre los que se incluyen los sistemas de IA de uso general, que generen contenido sintético de audio, imagen, vídeo o texto, velarán por que los resultados de salida del sistema de IA estén marcados en un formato legible por máquina y que sea posible detectar que han sido generados o manipulados de manera artificial. Los proveedores velarán por que sus soluciones técnicas sean eficaces, interoperables, sólidas y fiables en la medida en que sea técnicamente viable, teniendo en cuenta las particularidades y limitaciones de los diversos
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** Los proveedores de sistemas que generen audio, imagen, vídeo o texto sintéticos deben garantizar que sus salidas vayan marcadas en formato legible por máquina para detectar su origen artificial, salvo apoyo de edición estándar o fines legales específicos. Por su parte, los responsables del despliegue deben hacer público el carácter artificial de ultrafalsificaciones y de textos publicados sobre asuntos de interés público, salvo cuando estos últimos hayan pasado revisión humana con responsabilidad editorial.
- **Justificación:** Evalúa deberes de transparencia de contenido sintético en AI_ACT:art-50 sin nombrar RIA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.121 | Coseno smoke/e2e=0.538 | Coseno interno=0.586 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-020 · lookup · answer

- **Pregunta:** ¿Cuáles son los plazos máximos para notificar un incidente grave provocado por un sistema algorítmico de alto riesgo según su gravedad?
- **Gold:** RIA · Art. 73 (`AI_ACT:art-73`)
- **Extracto literal (≤ 600 car.):**
  > 2. La notificación a que se refiere el apartado 1 se efectuará inmediatamente después de que el proveedor haya establecido un vínculo causal entre el sistema de IA y el incidente grave o la probabilidad razonable de que exista dicho vínculo y, en cualquier caso, a más tardar quince días después de que el proveedor o, en su caso, el responsable del despliegue, tengan conocimiento del incidente grave.
  > El plazo para la notificación a que se refiere el párrafo primero tendrá en cuenta la magnitud del incidente grave.
  > 
  > 3. No obstante lo dispuesto en el apartado 2 del presente
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** La notificación a la autoridad de vigilancia del mercado debe efectuarse inmediatamente tras establecer o presumir un vínculo causal y como máximo en 15 días desde que se conozca el incidente. El plazo se reduce a un máximo de 2 días ante infracciones generalizadas o perturbaciones graves de infraestructuras críticas, y a un máximo de 10 días en caso de fallecimiento de una persona.
- **Justificación:** Lookup sobre plazos de 15, 10 y 2 días en AI_ACT:art-73 sin nombrar el RIA.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.111 | Coseno smoke/e2e=0.634 | Coseno interno=0.698 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK

---

### LK-021 · lookup · answer

- **Pregunta:** ¿Cuál es la fórmula matemática exacta para calcular el colchón anticíclico propio de cada banco según la Circular 2/2016?
- **Gold:** CBE 2/2016 · Norma 8 (`BDE_CIRCULAR_2_2016:norma-8`)
- **Extracto literal (≤ 600 car.):**
  > 2. El requerimiento de colchón de capital anticíclico calculado específicamente para cada entidad o grupo se determinará sobre el importe total de la exposición al riesgo calculado de conformidad con el artículo 92.3 del Reglamento (UE) n.º 575/2013, con las precisiones previstas en esta norma y en las normas 9 a 12 bis de esta circular, multiplicado por el porcentaje al que se refieren los apartados 3 y 4 de esta norma, de acuerdo con la siguiente fórmula:
  > [Fórmula publicada como imagen: consultar el texto oficial en el BOE]
  > Donde:
  > – CCAi: Denota el porcentaje del colchón
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** La expresión matemática exacta no figura en texto plano porque la Circular 2/2016 la publica como imagen en el apartado 2 de la Norma 8, por lo que debe consultarse directamente el texto oficial del BOE. El texto sí precisa que el requerimiento se aplica sobre el importe total de la exposición al riesgo (APRTotal) e incorpora las variables CCAi, RFPi pertinente, RFPTotal pertinente, CCASi,j y RFPi,j pertinente conforme al Reglamento (UE) n.º 575/2013 y las normas 9 a 12 bis.
- **Justificación:** Caso trampa obligatorio (ADR-003 §4 / D2): fórmula publicada como imagen en BDE_CIRCULAR_2_2016:norma-8.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.074 | Coseno smoke/e2e=0.550 | Coseno interno=0.557 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-022 · lookup · answer

- **Pregunta:** ¿Qué pagos quedan bloqueados hasta comunicar el importe máximo distribuible cuando un banco incumple su requerimiento combinado de colchones y qué factores multiplicadores aplican por cuartiles?
- **Gold:** CBE 2/2016 · Norma 24 (`BDE_CIRCULAR_2_2016:norma-24`)
- **Extracto literal (≤ 600 car.):**
  > b) El factor se determinará comparando el requerimiento combinado de colchones de capital con el capital de nivel 1 ordinario mantenido por la entidad que no se utilice para cumplir los requerimientos de fondos propios establecidos en las letras a), b) y c) del artículo 92.1 del Reglamento (UE) n.º 575/2013 ni, si ha lugar, el requerimiento de fondos propios adicionales para hacer frente a riesgos distintos del riesgo de apalancamiento excesivo, fijado con arreglo al artículo 68.2.a) de la Ley 10/2014:
  > i. Cuando dicho capital de nivel 1 ordinario sea inferior o igual al 25
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** Mientras no calcule y notifique el importe máximo distribuible (IMD), la entidad no puede repartir dividendos ni hacer distribuciones de capital de nivel 1 ordinario, asumir o pagar remuneraciones variables ni efectuar pagos de capital de nivel 1 adicional. El IMD resulta de multiplicar los beneficios intermedios y de cierre no incorporados a CET1 (netos de impuestos) por un factor según el déficit respecto al colchón: 0 si el CET1 libre es ≤ 25 %, 0,2 entre > 25 % y 50 %, 0,4 entre > 50 % y 75 %, y 0,6 entre > 75 % y < 100 %.
- **Justificación:** Evalúa restricciones de distribución y factores IMD en BDE_CIRCULAR_2_2016:norma-24 sin nombrar la circular.
- **Anti-leakage:** 5-gramas=0.045 | Jaccard smoke/e2e=0.121 | Coseno smoke/e2e=0.546 | Coseno interno=0.601 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-023 · lookup · answer

- **Pregunta:** ¿De cuántos días hábiles dispone una entidad de crédito para entregar su plan de conservación del capital tras constatar un déficit de colchones y qué medidas puede imponer el supervisor si no lo aprueba?
- **Gold:** CBE 2/2016 · Norma 25 (`BDE_CIRCULAR_2_2016:norma-25`)
- **Extracto literal (≤ 600 car.):**
  > a) Cuando una entidad de crédito no cumpla el requerimiento combinado de colchones de capital, o, en su caso, el requerimiento de colchón de ratio de apalancamiento a los que esté sujeta, elaborará un plan de conservación del capital y lo presentará a la autoridad competente. El plazo para la presentación del plan será de cinco días hábiles, a contar desde la fecha en que la entidad compruebe el incumplimiento de dicho requerimiento. No obstante, la autoridad competente podrá ampliar ese plazo a diez días hábiles, basándose en la situación individual de la entidad de
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** La entidad debe elaborar y presentar el plan de conservación del capital en un plazo de cinco días hábiles desde que compruebe el incumplimiento, ampliable a diez días hábiles por la autoridad competente según su escala y complejidad. Si el supervisor no aprueba el plan, puede exigir a la entidad aumentar sus fondos propios en un plazo concreto o imponer restricciones sobre las distribuciones más estrictas que las ordinarias.
- **Justificación:** Lookup sobre plazos y consecuencias del rechazo del plan en BDE_CIRCULAR_2_2016:norma-25 sin nombrar la circular.
- **Anti-leakage:** 5-gramas=0.033 | Jaccard smoke/e2e=0.098 | Coseno smoke/e2e=0.509 | Coseno interno=0.629 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### LK-024 · lookup · answer

- **Pregunta:** ¿Qué límite de descuento teórico y período mínimo de retención fija la Circular 2/2016 para la remuneración variable en instrumentos y qué supuestos activan su reducción o recuperación?
- **Gold:** CBE 2/2016 · Norma 39 (`BDE_CIRCULAR_2_2016:norma-39`)
- **Extracto literal (≤ 600 car.):**
  > 5. Las entidades incorporarán en su política remuneratoria cláusulas de reducción aplicables hasta el 100% de la remuneración variable total, así como cláusulas de recuperación de la remuneración ya satisfecha, ligadas ambas a un deficiente desempeño financiero de la entidad en su conjunto o de una división o área concreta de esta o de las exposiciones generadas por esa persona. A estos efectos, las entidades compararán la evaluación del desempeño realizada con el comportamiento a posteriori de algunas de las variables que contribuyeron a conseguir los objetivos. Entre los
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** La Circular 2/2016 permite aplicar un tipo de descuento teórico como máximo al 25 % de la remuneración variable total abonada en instrumentos diferidos al menos cinco años, con un período mínimo de retención de un año (reducible a seis meses para colectivo identificado no consejero ni alto directivo con diferimiento de cinco años). Las políticas deben prever cláusulas de reducción hasta el 100 % y de recuperación ante fallos graves de gestión de riesgos, necesidades imprevistas de capital, sanciones o condenas imputables y conductas irregulares.
- **Justificación:** Evalúa diferimiento, retención y malus/clawback en BDE_CIRCULAR_2_2016:norma-39 (nombra CBE 2/2016).
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.118 | Coseno smoke/e2e=0.423 | Coseno interno=0.643 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---
