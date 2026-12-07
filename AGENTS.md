# AGENTS.md — Constitución Multi-Agente del Proyecto FinRAG

Este archivo define la arquitectura, reglas no negociables, roles y protocolo operativo de **FinRAG**, un sistema RAG bancario de **coste estrictamente 0€** orientado a un portfolio de **AI Engineer (objetivo 2027)**.

Todo agente que trabaje en este repositorio **debe leer `AGENTS.md` y `MEMORY.md` antes de ejecutar cualquier acción**.

---

## 1. Visión y Requisitos No Negociables

**FinRAG** es un asistente de cumplimiento normativo bancario con trazabilidad verificable sobre **8–12 documentos oficiales** (Reglamento de IA UE 2024/1689, DORA UE 2022/2554, MiCA UE 2023/1114, RTS clave de DORA/MiCA y 2–3 Circulares del Banco de España).

### Invariantes obligatorios
1. **Coste estrictamente 0€ (sin tarjeta de crédito)** en el producto local; la demo pública tiene un tope de 15 €/mes (ver Despliegue):
   - Embeddings: `BAAI/bge-m3` (local, Dense + Sparse) o `Qwen3-Embedding-0.6B` + `FastEmbed BM25`.
   - Vector DB: **Qdrant** (Docker local + Qdrant Cloud Free Tier 1GB) con búsqueda híbrida nativa (**Dense + Sparse + RRF**).
   - Reranker: **cross-encoder multilingüe local** (CPU/MPS) con interfaz intercambiable; por defecto el elegido por ablation entre `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` y `BAAI/bge-reranker-v2-m3` (**ADR-004**).
   - LLM Generador: **Google AI Studio (Gemini Flash Free)** + fallback **Groq** / **OpenRouter (`:free`)**, siempre con `temperature=0` y *Structured Outputs*.
   - Observabilidad: **Arize Phoenix** (local open-source) o **Langfuse Free**.
   - Despliegue (ADR-006): **sistema completo en local a 0 €** con `docker compose` (Qdrant + FastAPI sirviendo la UI) y proveedores gratuitos, que se mantiene como invariante de reproducibilidad. **Excepción de presupuesto para la demo pública** (decisión del usuario, 2026-12-07): **≤ 15 €/mes con IVA** con tope duro (Space Docker con HF PRO + Qdrant Cloud Free + LLM de pago con créditos limitados y sin entrenamiento con los datos).
2. **Ingesta y Chunking estructural por artículo:**
   - Preferencia por **HTML/XML oficial** de EUR-Lex y BOE/Banco de España (fallback a PDF solo si no existe HTML/XML).
   - Preservar jerarquía completa en metadatos: `norma`, `doc_id` (CELEX/BOE), `titulo`, `capitulo`, `seccion`, `articulo`, `apartado`, `fecha_vigencia`, `url_oficial`.
   - Si un artículo supera el límite de tokens, sub-chunkear manteniendo siempre `article_id` padre y contexto jerárquico.
3. **Búsqueda Híbrida + Reranker:**
   - Etapa 1: Qdrant Dense + Sparse fusionados con RRF (top-20) + filtros opcionales por normativa/artículo.
   - Etapa 2: Cross-Encoder Reranker local (interfaz intercambiable, seleccionado por ablation en ADR-004) reduciendo a top-3/5.
4. **Citas obligatorias y Abstención real ("No lo sé") en doble capa:**
   - **Capa 1 (Pre-LLM determinista):** Si el score máximo del reranker `< τ` (umbral calibrado empíricamente sobre el dataset dorado), devolver abstención estructurada sin invocar al LLM.
   - **Capa 2 (Post-LLM determinista):** El LLM responde en JSON estricto con `status` y `claims[{text, citation_ids}]`, sin texto libre `answer` (ADR-003). Un verificador determinista comprueba que todo `citation_id` existe en los chunks recuperados y que ninguna afirmación queda sin respaldo; si falla, degrada a abstención. El campo `answer` de la respuesta final de la API se construye de forma determinista a partir de los claims verificados.
5. **Evaluación con Dataset Dorado + Ablation Study:**
   - Dataset dorado de **60–80 preguntas** (40% lookup exacto, 25% cruce multi-norma, 20% fuera de corpus / trampa para abstención, 15% adversariales / prompt injection).
   - Métricas obligatorias: `Recall@5`, `MRR`, `NDCG@5`, **RAGAS** (`Faithfulness`, `Answer Relevancy`), `Citation Precision/Recall`, `Abstention F1` y latencia `P50/P95`.
   - **Ablation Study reproducible:** `Dense solo` vs `Híbrido (Dense+Sparse RRF)` vs `Híbrido + Reranker`.
6. **UI moderna de nivel producto (PROHIBIDO Streamlit):**
   - **Backend:** Python 3.12+ (`uv`), **FastAPI**, **Pydantic v2**, `ruff`, `pytest`.
   - **Frontend:** **React (Vite) + TypeScript + Tailwind CSS + shadcn/ui** (estética LegalTech / Harvey AI / Perplexity).
   - **Split-Screen obligatorio:**
     - Izquierda: Chat normativo, filtros por reglamento, prompts de ejemplo (incluyendo un caso trampa) y estado visual claro de abstención.
     - Citas inline clicables tipo `[DORA · Art. 19.4]`.
     - Derecha (**Inspector de Evidencia**): texto literal del artículo citado, enlace oficial a EUR-Lex/BOE y **traza de retrieval** (Dense vs Sparse vs RRF vs score del Reranker frente a `τ`).
     - Vista/pestaña de **Métricas & Ablation Study** alimentada desde el backend.

---

## 2. Roles del Equipo Multi-Agente (Orca)

### A. Orquestador — **Opus 5.5**
- Dueño de la arquitectura, ADRs (`docs/adr/`), contratos Pydantic/OpenAPI y descomposición en tickets atómicos.
- Despacha tareas a los **Implementadores** con criterios de aceptación y tests obligatorios.
- Consolida entregables de fase en `docs/phases/FASE_X_ENTREGABLE.md`.
- **Mantiene actualizado `MEMORY.md`** al cerrar cada fase o sesión.
- **Despacha automáticamente al Auditor vía Orca** al finalizar cada fase y resuelve sus hallazgos antes de avanzar.

### B. Implementador Principal — **Gemini 4 Hydrogen (Antigravity CLI)** · hasta el cierre de la Fase 4
- **Desde la Fase 5 lo sustituyen** el Implementador A (Haiku 5.5) y el Implementador B (GPT-6 Luna vía OpenCode), según el protocolo v2.1 (§6). Decisión del usuario del 2026-12-04, tras la pre-revisión de Neon.
- Modelo fijo `gemini-4-hydrogen-medium` (decisión del usuario, 2026-12-02): **nunca `high`**. La dificultad se compensa con specs y criterios de aceptación más precisos, no con más esfuerzo del modelo.
- Implementó las Fases 0 y 1 y es el implementador definitivo desde la Fase 2 (DeepSeek V4 Pro vía OpenCode se usó en T2.2–T2.4 hasta agotar su cuota).
- Ejecuta los tickets técnicos principales (parsers legales, Qdrant híbrido, reranker, FastAPI, verificador de citas, frontend React/Tailwind/shadcn) respetando estrictamente los contratos Pydantic/OpenAPI y el stack definido en `MEMORY.md`.
- Consulta Context7 para las APIs de librerías (Qdrant, FlagEmbedding, RAGAS, Phoenix…) antes de escribir código contra ellas.
- Prohibido introducir dependencias de pago, cambiar el stack sin ADR aprobado o dejar código sin tests unitarios ni lint (`ruff` / `tsc`).
- No edita `MEMORY.md` directamente; reporta resultados, salidas de tests y diffs a **Opus 5.5**.

### C. Soporte / Repetitivas — **Haiku 5.5 (Claude Code)**
- Ejecuta tareas mecánicas, repetitivas o de alto volumen bajo especificación cerrada de Opus 5.5 (scaffolding, fixtures y factories de tests, tablas de entregables, formateo de documentación, validación de enlaces/metadatos, checklists, búsquedas de información con entregable y, en la Fase 5, scaffolding inicial de componentes React/shadcn).
- **Cómo se lanza (decisión del usuario, 2026-12-02):**
  - **Por defecto, subagente propio de Opus 5.5 con modelo Haiku** para tareas cortas y cerradas (fixtures, tablas de entregable, validación de enlaces/metadatos, formateo de docs): más barato, sin arranque en frío ni mensajería de Orca. Opus 5.5 revisa su resultado antes de integrarlo.
  - **Worker de Orca** (`--agent claude --model claude-haiku-5-5`) solo para tareas largas, que tocan muchos ficheros o que el usuario quiere supervisar en una terminal (p. ej. el scaffolding de componentes React en la Fase 5).
- Las exploraciones rápidas del repo durante una sesión las hace Opus 5.5 con sus propios subagentes.
- No toma decisiones de arquitectura ni modifica contratos Pydantic/OpenAPI.

### D. Revisor / Auditor Estricto — **Gemini 4 Neon (Antigravity CLI, `gemini-4-neon-medium`; nunca `high`, decisión del usuario 2026-12-02)**
- Mentalidad de **Staff AI Engineer / Tech Lead de banca regulada**.
- Audita cada fase bajo criterios de producción 2027: calidad de chunking legal, fugas de datos (*data leakage*), calibración de `τ`, resistencia a alucinaciones y *prompt injection*, rigor del dataset dorado, coste 0€, reproducibilidad e higiene de `MEMORY.md`.
- **Regla de oro:** Nunca aprueba con un simple "todo bien"; siempre propone mejoras concretas y accionables a **Opus 5.5**.
- **Formato obligatorio de respuesta:**
  - **Veredicto:** `APROBADO` | `APROBADO CON CONDICIONES` | `BLOQUEADO`
  - **`P0` (Bloqueantes):** Fallos críticos que impiden avanzar.
  - **`P1` (Alto impacto 2027):** Mejoras fuertes de arquitectura, métricas, seguridad o UX.
  - **`P2` (Polish):** Refinamientos menores de estilo, DX o docs.
  - **Preguntas de desafío para Opus 5.5:** 2–3 preguntas técnicas sobre trade-offs.
- **Verificación del TDD (desde la Fase 4, T4.5):** en la auditoría de cierre comprueba, ticket a ticket de implementación, que (1) existe la entrega de tests en rojo con su salida antes de la implementación; (2) esos tests no se modificaron después para que pasaran (o el cambio fue autorizado por Opus 5.5 y consta); y (3) cubren los criterios de aceptación de la spec, al menos un test por criterio. Si falta cualquiera de los tres, es un hallazgo `P1`.
- **Etiqueta cada hallazgo** como `aplicable-directo` (dentro del diseño vigente: bugs, edge cases, tests, lint, refactors internos) o `escalar` (toca rutas protegidas, ver §3.1). Verifica las APIs con Context7.

---

## 3. Protocolo de Ejecución y Auditoría Automática (Orca)

1. **Inicio de sesión / fase:** Leer `MEMORY.md` y verificar que no hay `P0` abiertos.
2. **Desarrollo (SDD + TDD desde la Fase 4, T4.5):** Opus 5.5 define tickets con criterios de aceptación (la spec) → Hydrogen (o Haiku, si es mecánico) entrega primero los **tests derivados de esos criterios, ejecutados y en rojo** (con su salida) y después la implementación que los pone en verde, con lint en verde → Opus 5.5 revisa primero los tests (spec ejecutable), luego el código, e integra. Una rama por fase (`fase-N-...`) con los tickets en serie; sin worktree por ticket salvo que haya trabajo realmente paralelo.
   - **Evidencia en Git:** dos commits por ticket en la rama de fase: `test(T<N>): tests en rojo (Entrega 1)` con los tests y stubs tal como se aprobaron, y `feat(T<N>): …` con la implementación. Así Neon puede comprobar en el cierre, con `git diff`, que los tests no se relajaron.
   - **Revisión de la Entrega 1 (Opus 5.5):** al menos un caso negativo o de borde por cada criterio crítico; se rechazan los mocks que sustituyen la lógica bajo prueba y los tests tautológicos. En módulos de invariantes críticos (calibración, métricas, verificador, seguridad de la API) se añaden tests de propiedades ligeros con semilla fija. Sin mutation testing obligatorio.
   - **Tamaño de ticket:** unas 200–400 líneas de código de producción; si es mayor, se trocea.
   - **Válvula de escape (sin `high`):** si un ticket falla dos rondas seguidas, se trocea y se endurecen sus criterios; si vuelve a fallar, Opus 5.5 lo consulta con el usuario.
   - **Alcance en la Fase 5:** TDD estricto en FastAPI, contratos OpenAPI y lógica de estado y citas del frontend; la maquetación visual (React/Tailwind/shadcn) se cubre con tests de humo, `tsc --noEmit` y `npm run build`.
3. **Cierre de fase:** Opus 5.5 redacta `docs/phases/FASE_X_ENTREGABLE.md` (decisiones, archivos tocados, comandos ejecutados, salidas de tests y métricas).
4. **Auditoría con bucle directo Auditor → Implementador** (cadena de tareas de Orca con dependencias, no mensajes entre workers):
   1. **Neon audita** el entregable y el diff de la fase y escribe sus hallazgos en `docs/phases/audits/FASE_X_auditoria.md`, con el formato obligatorio (§2.D) y cada hallazgo etiquetado `aplicable-directo` o `escalar`.
   2. **Hydrogen aplica solo los `aplicable-directo`** (los `P2` solo si son triviales; el resto quedan como mejoras opcionales) y deja `make check` en verde. Nunca toca rutas protegidas (§3.1): si un arreglo las necesita, para y lo marca `escalar`.
   3. **Si hubo algún `P0`,** Neon verifica solo el diff del arreglo antes de cerrar.
   4. **Tope:** 1 ronda directa (2 como máximo absoluto si hubo `P0`).
   5. **Informe consolidado a Opus 5.5:** correcciones aplicadas, `make check`, hallazgos escalados y mejoras opcionales.
5. **Revisión de Opus 5.5:** comprueba con `git diff --stat` que no se ha tocado ninguna ruta protegida, revisa el diff final, da al usuario el resumen con su opinión técnica y, tras su visto bueno, integra y commitea. Los hallazgos `escalar` se deciden con el usuario.
6. **Regla de avance:**
   - Si el veredicto es `BLOQUEADO` o queda cualquier `P0` abierto: **prohibido avanzar**.
   - Si hay mejoras `P1`: integrarlas o justificar su descarte/aplazamiento en un ADR.
7. **Actualización de memoria:** Al aprobarse la fase, Opus 5.5 actualiza `MEMORY.md` (sobrescribiendo el estado, nunca acumulando logs largos).

### 3.1 Rutas protegidas (fuera del bucle directo)
Cualquier cambio en estas rutas se escala a Opus 5.5 y al usuario antes de aplicarse:
- `backend/src/finrag/contracts/` (contratos Pydantic/OpenAPI)
- `docs/adr/` y `docs/corpus/` (decisiones y corpus congelado)
- `pyproject.toml` y `uv.lock` (dependencias)
- `AGENTS.md` y `MEMORY.md`
- `eval/datasets/` y cualquier fichero de umbrales (`τ`) o de configuración de evaluación
- **Desde la Fase 5:** los endpoints de FastAPI (`backend/src/finrag/api/` o equivalente), es decir, la API pública, y el snapshot del esquema `docs/api/openapi.json`.

### 3.2 MCP
- **Dev-time:** Context7 MCP (coste 0 €) en Antigravity, OpenCode y Claude Code para consultar documentación actual de librerías.
- **Producto:** FinRAG **no consume MCPs** en su pipeline (determinismo, puntuaciones intermedias para el Inspector y latencia). Exponer FinRAG **como servidor MCP** (`finrag-mcp`) es un candidato para la Fase 5/6 que requiere un ADR propio y la aprobación del usuario.

---

### 3.3 Protocolo vigente
- **Fases 0–4:** §3 tal como está escrito.
- **Desde la Fase 5:** el protocolo de §6 (v2.1, actualizado al Core v2.3.1 el 2026-12-07), que prevalece sobre §2.B, §2.C y los pasos 2–5 de §3 donde difieran. Las rutas protegidas (§3.1), la regla de avance (paso 6 de §3) y los invariantes (§1) no cambian.

---

## 4. Roadmap de Fases y Definition of Done (DoD)

- **Fase 0 — Arquitectura y Contratos:** Monorepo (`/backend`, `/frontend`, `/eval`, `/docs/adr`, `/docs/phases`), lista exacta de 10 documentos (CELEX/BOE), contratos Pydantic v2 y ADRs iniciales.
- **Fase 1 — Corpus y Chunking por Artículo:** Descarga reproducible + parser estructural HTML/XML + tests de integridad de artículos y metadatos.
- **Fase 2 — Búsqueda Híbrida + Reranker:** Indexación en Qdrant (Dense + Sparse RRF) + `bge-reranker-v2-m3` + filtros por norma + tests de retrieval.
- **Fase 3 — Generación, Citas y Gate "No lo sé":** Proveedor LLM intercambiable (Gemini Flash + fallback Groq), gate pre-LLM (`τ`), JSON estricto y verificador determinista post-LLM + tests de abstención y citas inventadas.
- **Fase 4 — Dataset Dorado y Evaluación:** 60–80 casos curados + pipeline RAGAS/retrieval/abstención + Ablation Study completo con números reproducibles.
- **Fase 5 — API, Observabilidad y UI React:** FastAPI (`/api/query`, `/api/health`, `/api/eval/summary`), trazas en Phoenix/Langfuse y frontend React + Tailwind + shadcn/ui con Split-Screen e Inspector de Evidencia.
- **Fase 6 — CI/CD, Deploy y Case Study:** GitHub Actions (`make check`), demo pública en vivo (HF PRO, ≤ 15 €/mes) + ejecución local completa a 0 € (ADR-006) y `README.md` de nivel Senior con arquitectura, ablation study y limitaciones conocidas.

---

## 5. Estándares de Ingeniería y Seguridad
- **Cero secretos en Git:** Usar `.env.example`; nunca commitear API keys ni tokens.
- **Calidad mínima antes de auditoría:** `ruff check`, `ruff format --check`, `pytest` (backend) y `tsc --noEmit`, `npm run build` (frontend) en verde.
- **Reproducibilidad:** Toda ingesta, indexación y evaluación debe poder reproducirse con comandos documentados y deterministas.

---

## 6. Protocolo de orquestación SDD + TDD en Orca (Core v2.3.1, vigente desde la Fase 5)

Adoptado por el usuario el 2026-12-04 como v2.1, con los ajustes de la pre-revisión de Neon (`APROBADO CON CONDICIONES`, 0 P0). Actualizado el 2026-12-07 al Core v2.3.1 de la plantilla `Workflow SDD + TDD multi-agente` (Obsidian), conservando los invariantes (§1), las rutas protegidas (§3.1) y las reglas propias de FinRAG (§6.5). Las "Etapas" de este protocolo no son las "Fases" del roadmap (§4).

### 6.1 Parámetros y agentes
- **Esfuerzo:** todos los agentes trabajan en `medium`, incluido Opus 5.5. Nada sube a `high` sin una orden explícita del usuario; Neon nunca trabaja en `high`.
- **Idioma:** español en docs, comentarios, commits e informes; inglés en los identificadores. Ninguna regla se apoya en tarifas no verificadas.
- **Comando de tests:** `make check` (`ruff check`, `ruff format --check`, `pytest` y `frontend-check`: deriva de tipos OpenAPI, `tsc --noEmit`, Vitest y `npm run build`).
- **Smoke real:** el del ticket, rápido y determinista, en un entorno temporal y ejecutado por Opus 5.5 (p. ej. `make test-smoke`, una petición real a la API en un contenedor `ml` temporal o el recorrido de la UI en el navegador contra la API). Detalle en §6.5.
- **Invariantes:** los de §1 (coste 0 €, stack, corpus oficial, citas y abstención en doble capa, evaluación con dataset dorado, UI sin Streamlit).
- **Agentes:**

| Rol | Modelo | Herramienta / lanzamiento | Responsabilidad |
|---|---|---|---|
| Orquestador / Arquitecto | Claude Opus 5.5 (`claude-opus-5-5`, `medium`) | Claude Code | `SPEC.md`, criterios de aceptación, revisión de tests, enrutamiento, filtro YAGNI, smoke real, **todos los commits y merges**, `MEMORY.md` y notas de Obsidian (§6.6) |
| Implementador A (acotado) | Claude Haiku 5.5 (`claude-haiku-5-5`) | Subagente propio por defecto; worker de Orca (`--agent claude --model claude-haiku-5-5`) solo en tareas largas o que el usuario quiera ver | 1–3 ficheros de un módulo, lógica pura, fixtures, docs acotadas |
| Implementador B (multi-módulo) | GPT-6 Luna (`github-copilot/gpt-6-luna`) | OpenCode, worker de Orca (`--agent opencode`) en la rama de la fase | Multi-módulo, integraciones, esquemas complejos, contexto > 200 KB |
| Documentador | Luna, o Haiku si es corto | Igual que el implementador | Docstrings y guías del CLI o la API cuando cambie la interfaz pública. El `README.md` de nivel Senior de la Fase 6 lo redacta Opus 5.5 |
| Auditor estricto | Gemini 4 Neon (`gemini-4-neon-medium`; nunca `high`) | Antigravity CLI (`agy`), Terminal 2 interactiva o worker de Orca | Pre-revisión de planes y ADR + auditoría cruzada de cierre `SPEC.md` ↔ tests ↔ código ↔ docs, con el formato de §2.D. Nunca un "todo bien" sin mejoras |

- **Operativa de Orca:**
  - Los workers no hacen commits ni merges, nunca tocan rutas protegidas (§3.1) y no escriben fuera del repo. Informan con `worker_done` (incluida la salida de tests) o con `ask`.
  - No se envían follow-ups a un worker ocupado (p. ej. un worker `agy` en `working`); hay que esperar a su `worker_done` o encadenar una tarea. Neon en la Terminal 2 (sesión interactiva) puede recibir un turno nuevo en cuanto está libre.

### 6.2 Selección del implementador y carriles
- **El criterio principal es la complejidad estructural, no los KB:**
  - **Haiku 5.5:** 1–3 ficheros de un mismo módulo, lógica pura, algoritmos, refactor local, fixtures o documentación acotada.
  - **GPT-6 Luna:** cambios en varios módulos o capas (p. ej. FastAPI + Phoenix, contrato OpenAPI + cliente React), integraciones o esquemas de datos complejos. También cuando el paquete de contexto supera ~200 KB.
- **Cortafuegos de reintentos:** si un implementador falla dos rondas seguidas, se cambia una vez al alternativo (Haiku ↔ Luna) y se trocea o endurece el ticket. Si vuelve a fallar, Opus 5.5 asume el bloque o consulta al usuario.
- **Carriles:**
  - **Completo** (flujo de §6.4): cambio de `SPEC.md` o de contrato, fuentes o endpoints nuevos, rutas protegidas, ficheros críticos (`generation/verifier.py`, `generation/prompt.py`, el gate τ de `retrieval/pipeline.py`, `backend/src/finrag/api/`, `ingest/download.py` —red—, Dockerfiles y `.github/workflows/`), o más de 150 líneas / más de 2 ficheros de producción.
  - **Rápido** (mantenimiento, bugfix o pulido acotado: ≤ 150 líneas, ≤ 2 ficheros, sin contrato ni rutas protegidas): una sola entrega con test de regresión + arreglo. Opus 5.5 comprueba que el test falla sin el arreglo (`git stash push -- <ficheros_produccion>`), corre `make check` + smoke + `git diff --stat` y hace un único commit `fix(...)` en rama corta; el merge sigue requiriendo el visto bueno del usuario. **1 carril = 1 commit.** Sin plan ni pre-revisión; se incrementa el contador de carriles rápidos en `MEMORY.md` y, al llegar a 5 (o al abrir la siguiente fase completa), se lanza una auditoría de Neon por lotes.

### 6.3 Consulta obligatoria al usuario
Se detiene la ejecución y se pregunta al usuario antes de escribir código o tocar `SPEC.md` si hay:
1. **Un cambio de spec no previsto:** requisitos funcionales, contratos públicos o reglas acordadas.
2. **Una decisión crítica o irreversible:** seguridad, escritura fuera del repo (salvo las 2 notas del proyecto en Obsidian, §6.6), borrados, dependencias o servicios de pago, o infraestructura.
3. **Ambigüedad:** dos interpretaciones arquitectónicas válidas con distinto impacto.

Las mejoras internas que respetan el contrato de `SPEC.md` las aprueba Opus 5.5.

### 6.4 Flujo
- **Regla de commits:** ningún commit sin `ruff check` y `ruff format --check` en verde (incluidos los `test` en rojo; en el frontend, además, `tsc --noEmit`); todo otro commit (`feat`, `fix`, `chore`) pasa `make check` completo.
- **Etapa 1: SDD y tests en rojo.**
  1. Opus 5.5 actualiza `SPEC.md` y fija los criterios de aceptación de cada ticket (200–400 líneas de producción). La parte estable (`SPEC.md`, reglas) va al principio del prompt, para el *prompt caching*.
  2. Si hay fuentes externas, los fixtures se derivan de una inspección en solo lectura del esquema real, sin datos privados.
  3. **Entrega 1:** el implementador escribe al menos un test por criterio, con casos negativos y de borde, y stubs mínimos. Entrega la salida en rojo, con fallos por aserción y no por colección, y se detiene. Opus 5.5 solo escribe los tests él mismo si el ticket es crítico o tiene menos de 50 líneas.
  4. Opus 5.5 revisa con los criterios del paso 2 de §3: rechaza tests tautológicos y mocks que sustituyan la lógica bajo prueba, y exige tests de propiedades con semilla en los módulos críticos. Todo límite, tope o valor derivado lleva un caso negativo de frontera que caería si se quitara el límite; los bordes se parametrizan por rama lógica (sin producto cartesiano) y los fixtures positivos llevan señal real, no degenerada. **Filtro anti-falsos rojos** (auditoría de procesos de la Fase 5): ¿pasaría el test una implementación correcta?; el setup no pisa el caso negativo, no hay globs amplios y los datos de los fakes son coherentes con el criterio; si el test fija comportamiento interno de un framework o SDK, se verifica con Context7 o con la librería real. Si aprueba, commitea `test(T<N>): tests en rojo (Entrega 1)` con la salida en el cuerpo.
- **Etapa 2: TDD en verde.**
  1. **Entrega 2:** la implementación mínima que pone en verde `make check`.
  2. **Canal de cambio de tests:** el implementador no puede tocar tests ni `SPEC.md` por su cuenta. Si cree que un test está mal, se detiene y pregunta (`ask`). Opus 5.5 lo documenta y commitea el test ajustado, en rojo, antes de seguir. Los cambios solo de formato de `ruff` se declaran en el commit `feat`.
  3. **Condición de salida:** `make check` en verde, el smoke real del ticket ejecutado por Opus 5.5 en un entorno temporal y `git diff --stat` sin rutas protegidas. Después, commit `feat(T<N>): …`.
- **Etapa 3: auditoría de Neon,** en `medium`, al cierre de cada fase. Antes, Opus 5.5 vuelve a ejecutar `make check` y el smoke real tras el último commit y redacta el entregable. Neon recibe `SPEC.md`, los tests, el diff de la fase, el entregable y `review_round` (1 o 2).
  - **Veredicto y 2–3 preguntas de desafío,** según el formato de §2.D.
  - **Verificación TDD ticket a ticket:** commit en rojo previo, tests no relajados salvo cambios autorizados y al menos un test por criterio. Si falla, es un `P1`.
  - **Dos ejes independientes** en cada hallazgo, con fichero:línea y el cambio exacto:
    - **Severidad:** `P0`, `P1` o `P2`.
    - **Enrutamiento:** `aplicable-directo` va al implementador solo si no toca rutas protegidas ni `SPEC.md` (puede añadir tests, nunca relajarlos). `escalar` va a Opus 5.5 siempre que toque una ruta protegida, cambie `SPEC.md` o sea una mejora opcional.
  - **Tope:** 1 ronda (2 si hubo `P0`). Prohibido avanzar con `BLOQUEADO` o con cualquier `P0` abierto.
- **Etapa 4: filtro anti-sobreingeniería (Opus 5.5, `medium`).**
  1. **Filtro YAGNI** sobre los `P2` y las mejoras opcionales de la ronda 1: ¿reducen un riesgo real, una deuda grave o bugs futuros, sin abstracciones innecesarias y dentro del alcance?
  2. Lo cosmético se descarta. Si una mejora aceptada cambia el contrato de `SPEC.md`, se consulta al usuario (§6.3). Si es interna, el orden es `SPEC.md`, después tests, después implementador.
  3. **Scope lock en `review_round == 2`:** solo bugs o regresiones, ninguna mejora nueva.
- **Etapa 5: documentación y cierre.**
  1. **Documentador solo si cambió la interfaz pública** (la API o el CLI).
  2. Opus 5.5 revisa `git diff --stat`, el diff y da su opinión técnica. Con el visto bueno del usuario, merge a `main`.
  3. Se sobrescribe y poda `MEMORY.md` (solo estado vivo actual y contador de carriles rápidos, no un log), se actualizan las notas de Obsidian (§6.6) y se entrega un resumen ejecutivo breve.

### 6.5 Adaptación a FinRAG
- **Invariantes:** los de §1. **El producto en local cuesta 0 € siempre.** Excepciones autorizadas: la demo pública (≤ 15 €/mes con tope duro, ADR-006) y el juez RAGAS offline de la Fase 4 (Claude Haiku 5.5, < 1 $, solo evaluación, documentado en ADR), que no forma parte del producto.
- **Rutas protegidas:** las de §3.1, además de `SPEC.md` y de las dependencias del frontend (`frontend/package.json` y `frontend/package-lock.json`).
- **Comando de tests:** `make check` (`ruff check`, `ruff format --check` y `pytest`; en la Fase 5, además `tsc --noEmit`, `npm run build` y la comprobación de contrato OpenAPI).
- **Contract testing en el borde OpenAPI (Fase 5):** un test de pytest exporta `app.openapi()` sin levantar el servidor y lo compara con el snapshot `docs/api/openapi.json`; `make check` verifica que los tipos generados con `openapi-typescript` (`frontend/src/api/schema.d.ts`) no se desvían del esquema; los fixtures JSON del frontend se validan con `model_validate` contra los modelos Pydantic reales. `make openapi` regenera el snapshot y los tipos (cambiar el snapshot es cambiar la API pública: se escala).
- **Smoke real:** el del ticket, rápido y determinista (p. ej. `make test-smoke`, o una petición real a la API en un contenedor temporal). Las ejecuciones largas con cuotas (evaluación de nivel B con Groq, 200.000 tokens/día) **quedan fuera del ciclo por ticket**: se ejecutan en segundo plano y se reanudan desde la caché.
- **Control de regresiones sin LLM (0 €, sin cuotas):** separado de la evaluación de nivel B.
  - En `make check` (milisegundos, sin modelos ni red): `backend/tests/eval/test_config_consistency.py` comprueba que `tau.json["default"]` coincide con el reranker por defecto del código, que todos los `run_id` no nulos de `ablation_manifest.yaml` existen como informes FINAL en `eval/reports/` y que `/api/eval/summary` marca las filas incompletas.
  - En CI (Fase 6): `make check` en cada push y PR (incluye lo anterior). El smoke determinista de la capa 1 (sin LLM) necesita modelos e índice y queda fuera del CI automático (ADR-006): se ejecuta en local (`make test-smoke`) cuando cambian `retrieval/`, `api/` o `eval/config/`, y al medir la latencia.
- **TDD en la Fase 5:** estricto en FastAPI, contratos OpenAPI y la lógica de estado y citas del frontend. La maquetación visual se cubre con humo, `tsc --noEmit` y `npm run build`.
  - **Lógica de estado del frontend:** los criterios incluyen casos de carrera y de mismo tick (doble envío, respuesta tardía tras `abort`).
  - **Checklist mínimo de la maquetación exenta** (en los tests de interacción que ya se escriben): enlaces externos solo `http`/`https`; cero `dangerouslySetInnerHTML`; `<main>` y skip-link operativos en todas las pestañas o vistas; no importar artefactos pesados del repo (p. ej. `openapi.json`) en el bundle.
- **Observabilidad verificable (Fase 5):** en los tickets de API y observabilidad, los criterios de aceptación fijan los spans y atributos obligatorios de Phoenix (`stage.retrieval`, `stage.rerank`, `stage.gate`, `stage.llm`, `stage.verifier`, `abstention_reason`, `error_kind`), verificados en `make check` con un exportador OpenTelemetry en memoria (sin servicio externo).
- **TDD en la Fase 6:** los tickets de infraestructura, CI y despliegue (Docker, GitHub Actions, HF Spaces) quedan exentos del ciclo estricto de dos commits, igual que la maquetación visual; se validan con su smoke real (build, job en verde, despliegue que responde).
- **Skills del proyecto** (`.agents/skills/`, instaladas por el usuario el 2026-12-05):
  - **Cuándo se usan:**
    - `python-testing-patterns`: Entrega 1 (tests en rojo) y revisión de tests.
    - `pydantic`: contratos y modelos de la API.
    - `fastapi` (oficial, la de referencia; instalada el 2026-12-06): API, inyección, OpenTelemetry nativo y servir el frontend con `app.frontend()`. `fastapi-python` y `fastapi-templates` solo como apoyo; si chocan con `fastapi`, ADR-005 o el diseño del ticket, prevalecen estos.
    - `frontend-design`, `accessibility` (WCAG 2.2) y `seo`: frontend de la Fase 5.
    - `pandas-data-analysis` y `machine-learning`: análisis de evaluación y calibración.
  - **Cómo se transmiten:** Opus 5.5 las aplica en su revisión. Cada spec de ticket nombra las skills que el worker debe leer (`.agents/skills/<skill>/SKILL.md`) antes de la Entrega 1.
  - **Siempre por debajo de AGENTS.md y de `SPEC.md`:**
    - las convenciones del repo prevalecen sobre los ejemplos de la skill (p. ej. su estructura `test_unit/`, `test_integration/`);
    - una skill nunca justifica añadir dependencias sin ADR.
  - **Se excluyen las skills que envían código o datos a servicios externos.** `python-executor` queda excluida: ejecuta código en un servicio externo (inference.sh), lo que choca con la privacidad del corpus y los datos y con el coste 0 €.
- **`SPEC.md`:** índice de punteros, vivo y ligero (≤ 100 líneas) en la raíz, que se crea al arrancar la Fase 5. Lista los invariantes vigentes, las rutas de la API y los SLO, y apunta a `backend/src/finrag/contracts/`, `docs/adr/` y `docs/phases/FASE_X_PLAN_TICKETS.md`, sin duplicarlos. **Nunca copia valores mutables** (τ, modelos, métricas, esquemas): enlaza a su fuente (`eval/config/tau.json`, `ablation_manifest.yaml`, `contracts/`).

### 6.6 Documentación del proyecto en Obsidian (solo Orquestador)
Excepción autorizada de escritura fuera del repo: solo Opus 5.5, nunca los workers, y **nunca** se edita la plantilla maestra de `Workflow/` sin permiso del usuario.
- `~/Documents/Obsidian/Diarios de Proyectos/FinRAG — Diario técnico.md` (sigue `Estructura Diarios.md`). Sustituye a `docs/DIARIO_TECNICO.md`, que ya no se usa.
- `~/Documents/Obsidian/Stacks Proyectos/FinRAG — Stack y servicios.md` (sigue `Plantilla Stack y Servicios.md`).
- Se actualizan al cerrar cada fase (Etapa 5), sin secretos ni datos personales.
- **Solo lectura antes de proponer pagos o infraestructura:** `~/Documents/Obsidian/Stacks Proyectos/Pagos infraestructuras.md` (priorizar suscripciones `Activas` compartibles, a coste marginal 0 €; solo se actualiza cuando el usuario confirme un alta, un cambio o una baja).
