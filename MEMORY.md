# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-12-08
- **Fase activa:** **Fase 6 CERRADA y fusionada en `main`** (merge `036f883`). Proyecto completo (Fases 0–6).
  - Demo: Space **público** `JLCorchero/finrag` (HF PRO, cpu-basic). Qdrant Cloud Free (eu-central-1) con 1.523 puntos. LLM Groq gratuito (`PROVIDER_ORDER=groq,openrouter`). Gasto real unos 10 €/mes (HF PRO).
    - Se redespliega con `make deploy-space SPACE=JLCorchero/finrag` (árbol limpio).
    - El ONNX está en el repo de modelo público `JLCorchero/bge-reranker-v2-m3-onnx-int8` (rev `c92dcde…`).
  - D3: p50 21,9 s y p95 24,9 s en el Space, dentro del SLO. D1: Gemini no medible (429 en su capa gratuita); se mantiene Groq por decisión del usuario.
  - CI: `check.yml` en push/PR; `qdrant-keepalive.yml` semanal, probado a mano desde `main`. gitleaks: 0 hallazgos reales. Licencia MIT. README Senior + `docs/DESPLIEGUE.md`.
  - T6.9 (addendum de la Fase 6, merge `5ff95e4`, desplegado 2026-12-08): la demo abre con la respuesta grabada de `dora-tlpt`; los chips usan las grabaciones de `frontend/src/demo/responses.json` (chunk aparte); insignia «Respuesta grabada…» + «Repetir en vivo»; franja «Cifras clave» desde `/api/eval/summary`; latencias ocultas en las respuestas grabadas (se grabaron en local en frío). Si se regraba la demo, actualizar la fecha de la insignia (viene de `generated_at`).
  - Ojo: `QDRANT_URL` en `.env` hace que el `ml` local apunte a Cloud; para trabajar en local hay que comentarla.
- **Rama / remoto:** `main` · `github.com/JLCorchero/JLFinRAG` (**público** desde el 2026-12-08, tras la auditoría de seguridad: APTO CON CONDICIONES, todas cumplidas).
- **Equipo (protocolo Core v2.3.1, AGENTS.md §6):** Opus 5.5 orquesta; Haiku 5.5 (Implementador A, subagente o worker Orca); GPT-6 Luna vía OpenCode `github-copilot/gpt-6-luna` (Implementador B); Neon audita. Todos en `medium`.
- **Última auditoría:** lote T6.9 (2026-12-08, ver abajo). Antes, Fase 6, `APROBADO CON CONDICIONES` (0 P0, 3 P1, 3 P2), en `docs/phases/audits/FASE_6_auditoria.md`. Todo aplicado; P1-3 (ADR-004) y P2-1 (`Retry-After` diario) escalados y aprobados por el usuario.
- **Bloqueantes (`P0`) abiertos:** ninguno.
- **Siguiente acción exacta:** proyecto publicado (repo y Space públicos). Pendiente: terminar el borrador de la web de portfolio.
- **Carriles rápidos desde la última auditoría:** 0. Auditoría por lotes de T6.9 (`docs/phases/audits/T6_9_auditoria.md`): `APROBADO CON CONDICIONES`, 0 P0; P1-1 aplicado (carrera de grabaciones tardías); P2-1 y P2-2 descartados por YAGNI.
- **Candidatos de alcance (no aprobados):** `finrag-mcp` (servidor MCP sobre el core). Requiere ADR y la aprobación del usuario.

---

## 2. Reglas de Trabajo Acordadas con el Usuario
- **Idioma:** todo en español (docstrings, comentarios, mensajes de error, commits, README, ADRs, docs e informes de workers) **salvo los identificadores de código**, que van en inglés. Los campos de dominio que ya están en español (`norma`, `articulo`, `apartado`, `fecha_vigencia`) se mantienen.
- **Consultar siempre** antes de decisiones críticas (corpus, modelos, umbrales, métricas, arquitectura, servicios) o de cualquier desviación respecto a `AGENTS.md` o a lo acordado.
- Los workers no hacen commit; integra y commitea el Orquestador.
- **SDD + TDD desde T4.5:** dos commits por ticket (`test(T<N>)` en rojo tal como se aprobó → `feat(T<N>)`). Desde la Fase 5 rige el protocolo v2.1 (AGENTS.md §6): Etapas 1–5, filtro YAGNI y scope lock en la ronda 2.
- **Esfuerzo:** todos los agentes en `medium`, nunca `high` salvo orden del usuario.
- **Excepción de coste solo para la evaluación:** el juez RAGAS es Claude Haiku 5.5 (< 1 $). El producto sigue a 0 €. Ver la revisión de la Fase 4 en ADR-003.
- **Auditoría** (AGENTS.md §6.4, Etapa 3): Neon audita; los `aplicable-directo` los aplica el implementador (Haiku o Luna) y los que tocan **rutas protegidas** (§3.1, incluidos `api/` y `docs/api/openapi.json`) los aplica Opus; Opus revisa `git diff --stat` y el diff final antes de commitear.
- `docs/DIARIO_TECNICO.md` ya no se usa (el diario vivo está en Obsidian); sigue en `.gitignore` y nunca se publica.

---

## 3. Invariantes Activos
- **Coste:** producto local 0 € estricto; demo pública ≤ 15 €/mes con IVA y tope duro (ADR-006).
- **Corpus:** 10 documentos oficiales (733 unidades → 1.688 chunks ≤ 400 tokens) en **español**, en versión consolidada vigente si existe (`docs/corpus/catalog.yaml`): AI Act, DORA, MiCA, RTS DORA 2024/1772, 1773 y 1774, RTS MiCA 2025/305 y Circulares BdE 2/2016, 5/2012 (transparencia, sustituye a la 4/2017) y 1/2026. Fuente UE: Cellar + SPARQL (EUR-Lex bloquea con WAF).
- **Pipeline RAG:** chunking por artículo/Norma (≤ 400 tokens) → Qdrant híbrido (Dense + Sparse RRF, top-20) → reranker cross-encoder (por defecto `bge-reranker-v2-m3` onnx-int8, top-k 10 → top-5, ADR-004; perfil rápido MiniLM fp32) → gate τ + LLM free tier (Groq → Gemini → OpenRouter) (`temperature=0`, JSON estricto) → verificador determinista de citas.
- **Evaluación:** 80 casos (32/20/16/12), split estratificado 24 `calibration` (τ solo con casos no adversariales) / 56 `test` (para reportar métricas, con IC95 bootstrap).
- **Respuesta:** el LLM devuelve solo `status` + `claims` (desviación de AGENTS.md §1.4 aprobada por el usuario, ADR-003); `answer` se deriva de los claims verificados (`normalize_claim` → `render_answer`).
- **Corpus congelado:** `docs/corpus/manifest.lock.json` (sha256 por documento; `make ingest` falla si un texto oficial cambia).
- **UI:** React (Vite) + TS + Tailwind + shadcn/ui (Split-Screen + Inspector de Evidencia). Sin Streamlit.

---

## 4. Stack y Decisiones Cerradas (ADRs)
| Componente | Decisión Oficial | ADR |
| :--- | :--- | :--- |
| Backend | Python 3.12+ (`uv`), FastAPI, Pydantic v2, ruff, pytest | `ADR-001` |
| Vector DB | Qdrant v1.20.2 (Docker local / Cloud Free 1 GB), `dense` + `sparse`, RRF nativo k=60, búsqueda exacta, colecciones versionadas + alias `finrag_chunks` | `ADR-001` |
| Embeddings | `BAAI/bge-m3` (Dense 1024 + Sparse) | `ADR-001` |
| Reranker | **`BAAI/bge-reranker-v2-m3` onnx-int8 por defecto** (lote 2, `max_length` 512, top-k 10, τ 0,1212, señal `max`); perfil rápido MiniLM fp32 (τ 0,2765); τ por reranker en `eval/config/tau.json`; SLO de la demo p50 ≤ 25 s / p95 ≤ 35 s; cambiar top-k, `max_length` o backend obliga a recalibrar y volver a ejecutar `test` | `ADR-004` (rev. Fase 4) |
| LLM | Groq (`openai/gpt-oss-20b`) → Gemini 3.8 Flash → OpenRouter (`ernie-5.5-flash-preview:free`); SDK `openai` + `google-genai` sin reintentos internos; timeout 10 s; caché en disco; traza `GenerationTrace` | `ADR-001` (rev. Fase 3) |
| Frontend | Vite + React + TS + Tailwind + shadcn/ui; tipos generados desde OpenAPI; sin streaming en v1 | `ADR-002` |
| API | `POST /api/query` (lock, 503 limpio), `GET /api/health`, `GET /api/eval/summary` → `list[AblationRow]`; τ servido desde `tau.json` | `ADR-002`, `ADR-005` |
| Deploy | Demo en vivo en Space Docker HF PRO (≤ 15 €/mes, tope duro) + Qdrant Cloud Free; local a 0 € con `docker compose` | `ADR-006` |
| Citas / Abstención | Gate τ pre-LLM + verificador post-LLM estructural (JSON, citas existentes = chunk recuperado, claims con cita, answer derivado). Sin θ léxico en v1 | `ADR-003` |
| Evaluación | Recall@5, MRR, NDCG@5, RAGAS (juez Claude Haiku 5.5; alternativa gratuita Groq qwen), Citation P/R, Abstention F1, P50/P95, IC95 por bootstrap; `ABLATION.md` desde el manifiesto (`make ablation`) | `ADR-003` (rev. Fase 4) |
| Observabilidad | OpenTelemetry nativo de FastAPI + Arize Phoenix local opcional; `tracer_provider` inyectable, nunca global; spans sin texto de usuario | `ADR-005` D3 |

---

## 5. Progreso por Fases y Auditorías
| Fase | Descripción | Estado | Auditoría Gemini 4 Neon | Entregable |
| :--- | :--- | :--- | :--- | :--- |
| Fase 0 | Arquitectura, Monorepo y Contratos Pydantic | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_0_ENTREGABLE.md` |
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_1_ENTREGABLE.md` |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_2_ENTREGABLE.md` |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_3_ENTREGABLE.md` |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `CERRADA` (nivel B completo) | `APROBADO CON CONDICIONES` (P1 resueltos) | `docs/phases/FASE_4_ENTREGABLE.md` |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `CERRADA` (en `main`) | `APROBADO CON CONDICIONES` (P1 aplicados) | `docs/phases/FASE_5_ENTREGABLE.md` |
| Fase 6 | CI/CD + Demo pública (HF PRO) + README Case Study 2027 | `CERRADA` (en `main`) | `APROBADO CON CONDICIONES` (todo aplicado) | `docs/phases/FASE_6_ENTREGABLE.md` |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
- **`P0`:** ninguno.
- **Abiertos:** ninguno. Mejora opcional: evaluar Gemini vía OpenRouter con créditos (ADR-006 D1).
- **Cerrados en la Fase 5:** `reranker_backend` en `EvalReportSummary`; `/api/eval/summary` desde el manifiesto; `verifier_error` frente a `provider_error` en spans; bundle sin `openapi.json` (323 → 284 kB).
- **Backlog:** detección temprana de `chunk_id` duplicados, miga de pan en el Inspector (P2-2 F5).
- **Deuda conocida:**
  - DORA está indexado en su versión original (Cellar no sirve el consolidado).
  - Hay 9 fórmulas en imagen del BOE que no se pueden citar.
  - El Mac de desarrollo es Intel: los modelos solo corren en el contenedor `ml`.

---

## 7. Métricas del Sistema (Ablation Study, `test` 56 casos; detalle en `eval/reports/ABLATION.md`)
| Configuración | Recall@5 | MRR | AbstF1 capa 1 | Citation Rec. (B) | AbstF1 e2e (B) | Faithfulness (B) | P50 e2e (B) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Dense solo | 0,838 | 0,818 | — | 0,775 | 0,821 | 0,945 | 3,7 s* |
| Híbrido RRF | 0,875 | 0,825 | — | 0,800 | 0,889 | 0,921 | 0,5 s* |
| + MiniLM fp32 (τ 0,2765) | 0,875 | 0,817 | 0,757 | 0,663 | 0,762 | 0,955 | 1,9 s* |
| **+ bge onnx-int8 (τ 0,1212, servida)** | **0,925** | **0,963** | **0,769** | **0,825** | **0,865** | 0,907 | 16,6 s |
| + bge fp32 (techo) | 0,913 | 0,958 | 0,741 | 0,825 | 0,889 | 0,897 | 29,7 s |

\* Latencias dominadas por la caché del LLM.

---

## 8. Comandos Rápidos de Verificación
```bash
make install        # uv sync --all-groups + npm ci (frontend)
make check          # ruff + format + pytest (717 passed) + frontend-check (deriva OpenAPI, tsc, vitest 63, build)
uv run pytest -m corpus -o addopts="-q --strict-markers"   # integridad del corpus real (12)
uv run pytest --cov=finrag.contracts --cov-report=term-missing
make ingest         # descarga + parseo + chunking → data/processed/chunks.jsonl (sha256 3388ebdb…)
make ingest-parse   # solo parseo/chunking offline
# Fase 2 (retrieval): modelos en el contenedor ml (D10)
make qdrant-up && curl -s localhost:6333/healthz        # Qdrant v1.20.2
make ml-build && make index                            # 1.ª vez ~43 min; luego reutiliza la caché
make test-models                                       # embedder y reranker reales (contenedor)
make test-smoke                                        # humo real sobre el corpus (7/8)
uv run pytest backend/tests/retrieval/test_qdrant_server.py -m qdrant -o addopts="-q --strict-markers"
docker compose run --rm ml uv run python -m finrag.retrieval search "<consulta>" --mode hybrid_rerank --tau 0.0
# Fase 3 (generación): claves en .env (GROQ_API_KEY, GOOGLE_API_KEY, OPENROUTER_API_KEY)
make ask Q="¿Qué exige DORA sobre copias de seguridad?"   # TAU ?= 0.1212 (bge onnx-int8)
docker compose run --rm ml uv run pytest backend/tests/generation/test_e2e_real.py -m "network and models and corpus and qdrant" -o addopts="-q --strict-markers -s"
git tag bench-<id> && git push origin bench-<id>       # benchmark del reranker en GitHub Actions (bench-minilm-* = solo MiniLM)
# Fase 5: API + UI
make openapi        # regenera docs/api/openapi.json y frontend/src/api/schema.d.ts (cambio de API pública: se escala)
docker compose run --rm -p 8000:8000 ml uv run uvicorn --factory finrag.api.app:create_app --host 0.0.0.0 --port 8000
npm --prefix frontend run dev                          # http://localhost:5173, proxy /api → :8000
docker compose --profile obs up -d phoenix             # Phoenix en :6006 (PHOENIX_COLLECTOR_ENDPOINT=http://phoenix:6006/v1/traces en ml)
# Evaluación (Fase 4): docker compose run --rm -e GIT_SHA=$(git rev-parse --short HEAD) ml uv run python -m eval.run --split test --mode hybrid_rerank --gate-signal max --top-k-candidates 10 --judge anthropic --min-interval-s 60 --tau-file eval/config/tau.json
make ablation       # regenera eval/reports/ABLATION.md desde eval/config/ablation_manifest.yaml
# Calibración de τ (solo calibration): docker compose run --rm ml uv run python -m eval.calibrate --reranker-model <m> --reranker-backend <b>
```
