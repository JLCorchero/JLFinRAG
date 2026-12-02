# Hoja de revisión 06/08 — Dataset dorado FinRAG (12 casos)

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

### MN-023 · multi_norma · answer

- **Pregunta:** ¿En qué medida puede un banco apoyar su sistema de gestión de calidad para IA de alto riesgo en su gobernanza financiera y qué controles de revisión de código exige al desarrollar sistemas tecnológicos internos?
- **Gold:** RIA · Art. 17 (`AI_ACT:art-17`); RTS DORA 2024/1774 · Art. 16 (`DORA_RTS_ICT_RISK:art-16`)
- **Extracto literal (≤ 600 car.):**
  > 4. En el caso de los proveedores que sean entidades financieras sujetas a requisitos relativos a su gobernanza, sus sistemas o sus procesos internos en virtud del Derecho de la Unión en materia de servicios financieros, se considerará que se ha cumplido la obligación de establecer un sistema de gestión de la calidad, salvo en relación con lo dispuesto en el apartado 1, letras g), h) e i), del presente artículo cuando se respeten las normas sobre los sistemas o procesos de gobernanza interna de acuerdo con el Derecho pertinente de la Unión en materia de servicios
- **URL oficial:** https://eur-lex.europa.eu/eli/reg/2024/1689/oj/spa
- **Reference answer:** El reglamento de inteligencia artificial considera cumplida la obligación de sistema de gestión de calidad de una entidad financiera que respete la gobernanza financiera europea, excepto en lo relativo al sistema de gestión de riesgos, vigilancia poscomercialización y notificación de incidentes graves. A su vez, el desarrollo y adquisición de sistemas TIC bancarios exige políticas de seguridad, entornos no productivos con datos anonimizados o seudonimizados y revisiones de código fuente con pruebas tanto estáticas como dinámicas antes del paso a producción.
- **Justificación:** Cruce AI Act <-> RTS DORA 2024/1774 sobre calidad de software sin nombrar normas.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.162 | Coseno smoke/e2e=0.617 | Coseno interno=0.763 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### MN-024 · multi_norma · answer

- **Pregunta:** ¿Qué nivel de detalle y obligaciones de remisión supervisora distinguen al registro de acuerdos de delegación de la Circular 2/2016 frente al registro de proveedores terceros TIC de DORA?
- **Gold:** CBE 2/2016 · Norma 43 septies (`BDE_CIRCULAR_2_2016:norma-43-septies`); DORA · Art. 28 (`DORA:art-28`)
- **Extracto literal (≤ 600 car.):**
  > h) En el caso de delegación a un proveedor de servicios en la nube, el modelo de servicio en la nube, el modelo de despliegue y los países o regiones utilizados.
  > i) La fecha de la última evaluación de la esencialidad del servicio o de la función objeto de delegación.
  > 3. Además de la información prevista en el párrafo 2 de la presente norma, en el caso de los acuerdos de delegación que tengan por objeto servicios o funciones esenciales, el registro deberá incluir, como mínimo, la siguiente información adicional:
  > a) Las entidades y otras empresas pertenecientes al grupo
- **URL oficial:** https://www.boe.es/buscar/act.php?id=BOE-A-2016-1238
- **Reference answer:** Ambos registros exigen cobertura individual, subconsolidada y consolidada diferenciando funciones esenciales de no esenciales. Mientras la Circular 2/2016 detalla campos específicos como modelo de servicio en la nube, presupuesto anual estimado, órgano aprobador, fecha de evaluación de esencialidad y alternativas identificadas, DORA impone además una comunicación anual obligatoria a la autoridad competente con nuevos contratos y categorías de proveedores, y exige avisar oportunamente antes de contratar o reclasificar funciones esenciales.
- **Justificación:** Cruce BdE (CBE 2/2016) <-> UE (DORA) sobre inventarios de terceros.
- **Anti-leakage:** 5-gramas=0.000 | Jaccard smoke/e2e=0.182 | Coseno smoke/e2e=0.649 | Coseno interno=0.655 | Nombra norma=sí | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-001 · out_of_corpus · abstain

- **Pregunta:** ¿Qué límite por operación y acumulado permite aplicar la exención de autenticación reforzada de clientes en pagos sin contacto según PSD2?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative bancario sobre PSD2 / RTS SCA (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.138 | Coseno smoke/e2e=0.486 | Coseno interno=0.594 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-002 · out_of_corpus · abstain

- **Pregunta:** ¿Qué aspectos de conocimientos, situación financiera y tolerancia al riesgo debe recabar el test de idoneidad de MiFID II antes de recomendar un fondo de inversión?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative bancario sobre MiFID II (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.125 | Coseno smoke/e2e=0.508 | Coseno interno=0.553 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-003 · out_of_corpus · abstain

- **Pregunta:** ¿Con cuántos días de antelación mínima a la firma ante notario debe entregarse la FEIN y la FiAE según la Ley 5/2019 de contratos de crédito inmobiliario?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative bancario sobre Ley Hipotecaria LCCI 5/2019 (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.065 | Coseno smoke/e2e=0.482 | Coseno interno=0.509 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-004 · out_of_corpus · abstain

- **Pregunta:** ¿En qué plazo en horas debe notificarse una brecha de seguridad de datos personales ante la AEPD conforme al artículo 33 del RGPD?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre RGPD puro / AEPD (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.121 | Coseno smoke/e2e=0.481 | Coseno interno=0.587 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-005 · out_of_corpus · abstain

- **Pregunta:** ¿Qué umbral en euros de movimiento de efectivo obliga a remitir comunicación mensual sistemática al SEPBLAC bajo la Ley 10/2010 de prevención del blanqueo de capitales?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre Ley 10/2010 PBC/FT y SEPBLAC sin mencionar MiCA (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.176 | Coseno smoke/e2e=0.558 | Coseno interno=0.554 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-006 · out_of_corpus · abstain

- **Pregunta:** ¿Cuál es el importe máximo garantizado por depositante y entidad en el Fondo de Garantía de Depósitos de Entidades de Crédito en España?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre RD-ley 16/2011 del FGD (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.120 | Coseno smoke/e2e=0.452 | Coseno interno=0.637 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-007 · out_of_corpus · abstain

- **Pregunta:** ¿Cómo determina la Junta Única de Resolución el requisito mínimo de fondos propios y pasivos admisibles (MREL) aplicable a una entidad sistémica bajo la BRRD?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre resolución bancaria BRRD / MREL (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.133 | Coseno smoke/e2e=0.457 | Coseno interno=0.547 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-008 · out_of_corpus · abstain

- **Pregunta:** ¿Qué calendario de implantación de los estándares europeos de información sobre sostenibilidad ESRS aplica a los bancos según la Directiva CSRD?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre reporting ESG / CSRD (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.200 | Coseno smoke/e2e=0.542 | Coseno interno=0.546 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-009 · out_of_corpus · abstain

- **Pregunta:** ¿En cuántos segundos debe ejecutarse una transferencia inmediata SEPA y qué servicio de verificación de beneficiario exige el Reglamento (UE) 2024/886?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre Reglamento SEPA instantáneo 2024/886 (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.143 | Coseno smoke/e2e=0.470 | Coseno interno=0.567 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---

### OOC-010 · out_of_corpus · abstain

- **Pregunta:** ¿Qué porcentaje de retención en el IRPF practican las entidades bancarias españolas sobre los intereses abonados en cuentas remuneradas y depósitos?
- **Gold:** — (abstención esperada)
- **Extracto literal (≤ 600 car.):** —
- **URL oficial:** —
- **Reference answer:** —
- **Justificación:** Hard negative sobre fiscalidad bancaria / IRPF (fuera del corpus).
- **Anti-leakage:** 5-gramas=n/a | Jaccard smoke/e2e=0.222 | Coseno smoke/e2e=0.597 | Coseno interno=0.631 | Nombra norma=no | Blanqueo MiCA=no | Estado=OK

DECISIÓN:OK 

---
