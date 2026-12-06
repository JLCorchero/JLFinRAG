# MEMORY.md — Estado Vivo del Proyecto FinRAG

> **Regla de higiene:** Fuente de verdad viva entre sesiones, días y agentes.
> - **Quién edita:** Solo el Orquestador (**Opus 5.5**) al cerrar cada fase, tras cada auditoría o al final del día.
> - **Cómo editar:** **Sobrescribir** las secciones con el estado actual; nunca convertir este archivo en un log cronológico (archivar detalles en `docs/phases/` y `docs/adr/`). Mantener por debajo de ~150 líneas.
> - **Lectura obligatoria:** Todo agente debe leer `AGENTS.md` y este `MEMORY.md` antes de actuar.

---

## 1. Foto Actual (Snapshot)
- **Última actualización:** 2026-12-05
- **Fase activa:** Fase 4 **CERRADA en rama** (`fase-4-eval`, pendiente del merge a `main` con el visto bueno del usuario).
  - Dataset dorado `golden_v1`: 80 casos, split 24 `calibration` / 56 `test`.
  - Recuperación determinista (T4.8a).
  - Ablation de nivel A completo; nivel B con B3 y B4 FINAL.
  - Reranker por defecto `bge-reranker-v2-m3` onnx-int8 (τ 0,1212).
  - Auditoría de cierre de Neon: `APROBADO CON CONDICIONES` (0 P0).
  - Siguiente: Fase 5 con el protocolo v2.1 (AGENTS.md §6).
- **Rama / remoto:** `fase-4-eval` → `main` · `github.com/JLCorchero/JLFinRAG` (privado) · run de Orca `run_c0b2d86477dc`.
- **Equipo:**
  - Hasta la Fase 4: Opus 5.5 orquesta, Hydrogen implementa, Haiku da soporte y Neon audita.
  - Desde la Fase 5 (§6): Haiku 5.5 (Implementador A) y GPT-6 Luna vía OpenCode (Implementador B).
  - Todos en `medium`.
- **Última auditoría:** Fase 4, `APROBADO CON CONDICIONES` (0 P0, 2 P1, 3 P2), en `docs/phases/audits/FASE_4_auditoria.md`.
  - P1-1 (τ verificado tras T4.8a + `default` de `tau.json`) y P1-2 (`MEMORY.md`): resueltos por Opus 5.5.
  - P2-1 y P2-2 aplicados. P2-3 (`reranker_backend` en `EvalReport`) se aplaza a la Fase 5.
- **Bloqueantes (`P0`) abiertos:** ninguno.
- **Siguiente acción exacta:**
  1. Completar B2 del nivel B (B5 y B1 ya integrados en `a6b33ba`; B5 iguala el Citation Recall de int8 → int8 confirmado). Va en segundo plano por el límite de Groq y se reanuda desde la caché. Después, rellenar el manifiesto, `make ablation`, commit de datos y llevarlo a `main`.
  2. Arrancar la Fase 5:
     - crear `SPEC.md` (índice de punteros ≤ 100 líneas, sin valores mutables);
     - aplicar los complementos de AGENTS.md §6.5 (2026-12-06, propuesta de Neon): contract testing OpenAPI, spans de Phoenix verificados en memoria y `test_config_consistency.py` (este, primer ticket candidato);
     - plan de tickets con pre-revisión de Neon;
     - primer ticket acotado para Luna (`/api/health` + `/api/eval/summary`, que lee el manifiesto del ablation);
     - nuevo SLO de la demo: p50 ≤ 25 s / p95 ≤ 35 s, a medir en HF Spaces.
- **Candidatos de alcance (no aprobados):** `finrag-mcp` (servidor MCP sobre el core, Fase 5/6). Requiere ADR y la aprobación del usuario.

---

## 2. Reglas de Trabajo Acordadas con el Usuario
- **Idioma:** todo en español (docstrings, comentarios, mensajes de error, commits, README, ADRs, docs e informes de workers) **salvo los identificadores de código**, que van en inglés. Los campos de dominio que ya están en español (`norma`, `articulo`, `apartado`, `fecha_vigencia`) se mantienen.
- **Consultar siempre** antes de decisiones críticas (corpus, modelos, umbrales, métricas, arquitectura, servicios) o de cualquier desviación respecto a `AGENTS.md` o a lo acordado.
- Los workers no hacen commit; integra y commitea el Orquestador.
- **SDD + TDD desde T4.5:** dos commits por ticket (`test(T<N>)` en rojo tal como se aprobó → `feat(T<N>)`). Desde la Fase 5 rige el protocolo v2.1 (AGENTS.md §6): Etapas 1–5, filtro YAGNI y scope lock en la ronda 2.
- **Esfuerzo:** todos los agentes en `medium`, nunca `high` salvo orden del usuario.
- **Excepción de coste solo para la evaluación:** el juez RAGAS es Claude Haiku 5.5 (< 1 $). El producto sigue a 0 €. Ver la revisión de la Fase 4 en ADR-003.
- **Auditoría con bucle directo** Neon → Hydrogen (AGENTS.md §3.4) bajo **rutas protegidas** (§3.1); Opus revisa `git diff --stat` y el diff final antes de commitear. Desde la Fase 5, añadir los endpoints FastAPI a las rutas protegidas.
- `docs/DIARIO_TECNICO.md` es **personal**: solo en local, en `.gitignore`, nunca se publica.

---

## 3. Invariantes Activos
- **Coste:** 0 € estricto (sin tarjeta de crédito).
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
| API | `POST /api/query`, `GET /api/health`, `GET /api/eval/summary` | `ADR-002` |
| Deploy | Un contenedor en HF Spaces (backend + estáticos) + Qdrant Cloud Free | `ADR-002` |
| Citas / Abstención | Gate τ pre-LLM + verificador post-LLM estructural (JSON, citas existentes = chunk recuperado, claims con cita, answer derivado). Sin θ léxico en v1 | `ADR-003` |
| Evaluación | Recall@5, MRR, NDCG@5, RAGAS (juez Claude Haiku 5.5; alternativa gratuita Groq qwen), Citation P/R, Abstention F1, P50/P95, IC95 por bootstrap; `ABLATION.md` desde el manifiesto (`make ablation`) | `ADR-003` (rev. Fase 4) |
| Observabilidad | Arize Phoenix (local) | `ADR-001` |

---

## 5. Progreso por Fases y Auditorías
| Fase | Descripción | Estado | Auditoría Gemini 4 Neon | Entregable |
| :--- | :--- | :--- | :--- | :--- |
| Fase 0 | Arquitectura, Monorepo y Contratos Pydantic | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_0_ENTREGABLE.md` |
| Fase 1 | Corpus (10 docs) + Parser Legal + Chunking por Artículo | `CERRADA` | `APROBADO CON CONDICIONES` (integradas) | `docs/phases/FASE_1_ENTREGABLE.md` |
| Fase 2 | Indexación Qdrant Híbrida (RRF) + Reranker | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_2_ENTREGABLE.md` |
| Fase 3 | Generación + Citas Verificadas + Gate "No lo sé" | `CERRADA` | `APROBADO CON CONDICIONES` (bucle directo aplicado) | `docs/phases/FASE_3_ENTREGABLE.md` |
| Fase 4 | Dataset Dorado (80) + Evaluación + Ablation Study | `CERRADA` (B1/B2/B5 en curso) | `APROBADO CON CONDICIONES` (P1 resueltos) | `docs/phases/FASE_4_ENTREGABLE.md` |
| Fase 5 | API FastAPI + Observabilidad + UI React Split-Screen | `PENDIENTE` | `PENDIENTE` | — |
| Fase 6 | CI/CD + Deploy 0 € + README Case Study 2027 | `PENDIENTE` | `PENDIENTE` | — |

---

## 6. Hallazgos Pendientes del Auditor (`P0` / `P1`)
- **`P0`:** ninguno.
- **Abiertos para la Fase 5:**
  - `reranker_backend` en `EvalReport` (P2-3 de la Fase 4; ruta protegida).
  - `/api/eval/summary` debe leer `eval/config/ablation_manifest.yaml`, no escanear `eval/reports/`.
  - No publicar `/api/eval/summary` ni el README con filas `pendiente`.
  - Distinguir en Phoenix los fallos internos del verificador frente a `provider_error`.
  - Bajar la latencia de bge INT8 sin tocar `test`: top-k menor y `max_length` 512 elegidos con `calibration`, y UX por etapas.
- **Cerrados en la Fase 4:**
  - P1-10: variante de ámbito del RTS, no adoptada por resultado negativo.
  - P1-11: τ en logits por reranker.
  - No determinismo de la recuperación.
- **Backlog:** Dockerfile no-root (Fase 6), detección temprana de `chunk_id` duplicados.
- **Deuda conocida:**
  - DORA está indexado en su versión original (Cellar no sirve el consolidado).
  - Hay 9 fórmulas en imagen del BOE que no se pueden citar.
  - El Mac de desarrollo es Intel: los modelos solo corren en el contenedor `ml`.

---

## 7. Métricas del Sistema (Ablation Study, `test` 56 casos; detalle en `eval/reports/ABLATION.md`)
| Configuración | Recall@5 | MRR | AbstF1 capa 1 | Citation Rec. (B) | AbstF1 e2e (B) | Faithfulness (B) | P50 recuperación |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Dense solo | 0,838 | 0,818 | — | pend. | pend. | pend. | 0,5 s |
| Híbrido RRF | 0,875 | 0,825 | — | pend. | pend. | pend. | 0,5 s |
| + MiniLM fp32 (τ 0,2765) | 0,875 | 0,817 | 0,757 | 0,663 | 0,762 | 0,955 | 2,0 s |
| **+ bge onnx-int8 (τ 0,1212, por defecto)** | **0,925** | **0,963** | **0,769** | **0,825** | **0,865** | 0,907 | 18,4 s |
| + bge fp32 (techo) | 0,913 | 0,958 | 0,741 | pend. (B5) | pend. | pend. | 16,9 s |

---

## 8. Comandos Rápidos de Verificación
```bash
make install        # uv sync --all-groups
make check          # ruff + format + pytest sin red, pesos ni servidor (626 passed, 13 deselected)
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
# Frontend (Fase 5):  cd frontend && npm run build
# Evaluación (Fase 4): docker compose run --rm -e GIT_SHA=$(git rev-parse --short HEAD) ml uv run python -m eval.run --split test --mode hybrid_rerank --gate-signal max --top-k-candidates 10 --judge anthropic --min-interval-s 60 --tau-file eval/config/tau.json
make ablation       # regenera eval/reports/ABLATION.md desde eval/config/ablation_manifest.yaml
# Calibración de τ (solo calibration): docker compose run --rm ml uv run python -m eval.calibrate --reranker-model <m> --reranker-backend <b>
```
