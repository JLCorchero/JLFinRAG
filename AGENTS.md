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
   - Reranker: **`BAAI/bge-reranker-v2-m3`** (local CPU/MPS) con interfaz intercambiable.
   - LLM Generador: **Google AI Studio (Gemini Flash Free)** + fallback **Groq** / **OpenRouter (`:free`)**, siempre con `temperature=0` y *Structured Outputs*.
   - Observabilidad: **Arize Phoenix** (local open-source) o **Langfuse Free**.
   - Despliegue: Frontend en **Vercel / Cloudflare Pages Free** (o servido desde FastAPI) + Backend en **Hugging Face Spaces (Docker Free)** + **Qdrant Cloud Free**.
2. **Ingesta y Chunking estructural por artículo:**
   - Preferencia por **HTML/XML oficial** de EUR-Lex y BOE/Banco de España (fallback a PDF solo si no existe HTML/XML).
   - Preservar jerarquía completa en metadatos: `norma`, `doc_id` (CELEX/BOE), `titulo`, `capitulo`, `seccion`, `articulo`, `apartado`, `fecha_vigencia`, `url_oficial`.
   - Si un artículo supera el límite de tokens, sub-chunkear manteniendo siempre `article_id` padre y contexto jerárquico.
3. **Búsqueda Híbrida + Reranker:**
   - Etapa 1: Qdrant Dense + Sparse fusionados con RRF (top-20) + filtros opcionales por normativa/artículo.
   - Etapa 2: Cross-Encoder Reranker (`bge-reranker-v2-m3`) reduciendo a top-3/5.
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

### B. Implementador Principal — **DeepSeek V4 Pro (OpenCode CLI, plan OpenCode Go)**
- Desde la Fase 2 sustituye a Gemini 4 Hydrogen, que implementó las Fases 0 y 1.
- Ejecuta los tickets técnicos principales (parsers legales, Qdrant híbrido, reranker, FastAPI, verificador de citas, frontend React/Tailwind/shadcn) respetando estrictamente los contratos Pydantic/OpenAPI y el stack definido en `MEMORY.md`.
- Prohibido introducir dependencias de pago, cambiar el stack sin ADR aprobado o dejar código sin tests unitarios ni lint (`ruff` / `tsc`).
- No edita `MEMORY.md` directamente; reporta resultados, salidas de tests y diffs a **Opus 5.5**.

### C. Tareas Repetitivas / Soporte — **Haiku 5.5 (Claude Code)**
- Ejecuta tareas mecánicas, repetitivas o de alto volumen bajo especificación cerrada de Opus 5.5 (scaffolding, fixtures de tests, formateo de documentación, validación de enlaces/metadatos, checklists).
- No toma decisiones de arquitectura ni modifica contratos Pydantic/OpenAPI.

### D. Revisor / Auditor Estricto — **Gemini 4 Neon (Antigravity CLI)**
- Mentalidad de **Staff AI Engineer / Tech Lead de banca regulada**.
- Audita cada fase bajo criterios de producción 2027: calidad de chunking legal, fugas de datos (*data leakage*), calibración de `τ`, resistencia a alucinaciones y *prompt injection*, rigor del dataset dorado, coste 0€, reproducibilidad e higiene de `MEMORY.md`.
- **Regla de oro:** Nunca aprueba con un simple "todo bien"; siempre propone mejoras concretas y accionables a **Opus 5.5**.
- **Formato obligatorio de respuesta:**
  - **Veredicto:** `APROBADO` | `APROBADO CON CONDICIONES` | `BLOQUEADO`
  - **`P0` (Bloqueantes):** Fallos críticos que impiden avanzar.
  - **`P1` (Alto impacto 2027):** Mejoras fuertes de arquitectura, métricas, seguridad o UX.
  - **`P2` (Polish):** Refinamientos menores de estilo, DX o docs.
  - **Preguntas de desafío para Opus 5.5:** 2–3 preguntas técnicas sobre trade-offs.

---

## 3. Protocolo de Ejecución y Auditoría Automática (Orca)

1. **Inicio de sesión / fase:** Leer `MEMORY.md` y verificar que no hay `P0` abiertos.
2. **Desarrollo:** Opus 5.5 define tickets → Implementadores ejecutan en worktrees/ramas limpias con tests y lint en verde → Opus 5.5 integra.
3. **Cierre de fase:** Opus 5.5 redacta `docs/phases/FASE_X_ENTREGABLE.md` (decisiones, archivos tocados, comandos ejecutados, salidas de tests y métricas).
4. **Auditoría automática en Orca:** Opus 5.5 despacha un worker de revisión a **Antigravity CLI (Gemini 4 Neon)** pasando la ruta del entregable, los archivos/diffs clave y el formato obligatorio de auditoría (`Veredicto`, `P0`, `P1`, `P2`, preguntas de desafío).
5. **Regla de avance:**
   - Si el veredicto es `BLOQUEADO` o existe cualquier `P0`: **prohibido avanzar**. Corregir y relanzar auditoría en Orca.
   - Si hay mejoras `P1`: integrarlas o justificar su descarte/aplazamiento en un ADR.
6. **Actualización de memoria:** Al aprobarse la fase, Opus 5.5 actualiza `MEMORY.md` (sobrescribiendo el estado, nunca acumulando logs largos).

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
