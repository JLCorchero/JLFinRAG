# AGENTS.md — Constitución Multi-Agente del Proyecto FinRAG

Este archivo define la arquitectura, reglas no negociables, roles y protocolo operativo de **FinRAG**, un sistema RAG bancario de **coste estrictamente 0€** orientado a un portfolio de **AI Engineer (objetivo 2027)**.

Todo agente que trabaje en este repositorio **debe leer `AGENTS.md` y `MEMORY.md` antes de ejecutar cualquier acción**.

---

## 1. Visión y Requisitos No Negociables

**FinRAG** es un asistente de cumplimiento normativo bancario con trazabilidad verificable sobre **8–12 documentos oficiales** (Reglamento de IA UE 2024/1689, DORA UE 2022/2554, MiCA UE 2023/1114, RTS clave de DORA/MiCA y 2–3 Circulares del Banco de España).

### Invariantes obligatorios
1. **Coste estrictamente 0€ (sin tarjeta de crédito):**
   - Embeddings: `BAAI/bge-m3` (local, Dense + Sparse) o `Qwen3-Embedding-0.6B` + `FastEmbed BM25`.
   - Vector DB: **Qdrant** (Docker local + Qdrant Cloud Free Tier 1GB) con búsqueda híbrida nativa (**Dense + Sparse + RRF**).
   - Reranker: **cross-encoder multilingüe local** (CPU/MPS) con interfaz intercambiable; por defecto el elegido por ablation entre `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` y `BAAI/bge-reranker-v2-m3` (**ADR-004**).
   - LLM Generador: **Google AI Studio (Gemini Flash Free)** + fallback **Groq** / **OpenRouter (`:free`)**, siempre con `temperature=0` y *Structured Outputs*.
   - Observabilidad: **Arize Phoenix** (local open-source) o **Langfuse Free**.
   - Despliegue: Frontend en **Vercel / Cloudflare Pages Free** (o servido desde FastAPI) + Backend en **Hugging Face Spaces (Docker Free)** + **Qdrant Cloud Free**.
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

### B. Implementador Principal — **Gemini 4 Hydrogen (Antigravity CLI)**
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
- **Desde la Fase 5:** los endpoints de FastAPI (`backend/src/finrag/api/` o equivalente), es decir, la API pública.

### 3.2 MCP
- **Dev-time:** Context7 MCP (coste 0 €) en Antigravity, OpenCode y Claude Code para consultar documentación actual de librerías.
- **Producto:** FinRAG **no consume MCPs** en su pipeline (determinismo, puntuaciones intermedias para el Inspector y latencia). Exponer FinRAG **como servidor MCP** (`finrag-mcp`) es un candidato para la Fase 5/6 que requiere un ADR propio y la aprobación del usuario.

---

## 4. Roadmap de Fases y Definition of Done (DoD)

- **Fase 0 — Arquitectura y Contratos:** Monorepo (`/backend`, `/frontend`, `/eval`, `/docs/adr`, `/docs/phases`), lista exacta de 10 documentos (CELEX/BOE), contratos Pydantic v2 y ADRs iniciales.
- **Fase 1 — Corpus y Chunking por Artículo:** Descarga reproducible + parser estructural HTML/XML + tests de integridad de artículos y metadatos.
- **Fase 2 — Búsqueda Híbrida + Reranker:** Indexación en Qdrant (Dense + Sparse RRF) + `bge-reranker-v2-m3` + filtros por norma + tests de retrieval.
- **Fase 3 — Generación, Citas y Gate "No lo sé":** Proveedor LLM intercambiable (Gemini Flash + fallback Groq), gate pre-LLM (`τ`), JSON estricto y verificador determinista post-LLM + tests de abstención y citas inventadas.
- **Fase 4 — Dataset Dorado y Evaluación:** 60–80 casos curados + pipeline RAGAS/retrieval/abstención + Ablation Study completo con números reproducibles.
- **Fase 5 — API, Observabilidad y UI React:** FastAPI (`/api/query`, `/api/health`, `/api/eval/summary`), trazas en Phoenix/Langfuse y frontend React + Tailwind + shadcn/ui con Split-Screen e Inspector de Evidencia.
- **Fase 6 — CI/CD, Deploy 0€ y Case Study:** GitHub Actions (lint + tests + eval smoke), deploy gratuito funcional y `README.md` de nivel Senior con arquitectura, ablation study y limitaciones conocidas.

---

## 5. Estándares de Ingeniería y Seguridad
- **Cero secretos en Git:** Usar `.env.example`; nunca commitear API keys ni tokens.
- **Calidad mínima antes de auditoría:** `ruff check`, `ruff format --check`, `pytest` (backend) y `tsc --noEmit`, `npm run build` (frontend) en verde.
- **Reproducibilidad:** Toda ingesta, indexación y evaluación debe poder reproducirse con comandos documentados y deterministas.
