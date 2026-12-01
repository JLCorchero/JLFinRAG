# Fase 3 — Entregable: Generación, Citas y Gate "No lo sé"

- **Rama:** `fase-3-generation` (13 commits sobre `main`: 52 ficheros, +9 123 / −84)
- **Plan:** `docs/phases/FASE_3_PLAN_TICKETS.md` (rev. 2, pre-revisión de Neon `APROBADO CON CONDICIONES`)
- **ADR:** ADR-004 (reranker, nuevo y aceptado) · ADR-001 (revisión de la Fase 3: cadena LLM) · ADR-003 (aplicado sin cambios de diseño)
- **Equipo:** Hydrogen (T3.0–T3.4, T3.7, T3.7b en `medium`; T3.5 y T3.6 en `high`) · Neon (3 pre-revisiones del ADR-004, 1 del plan y 1 consulta sobre los SDK) · Opus 5.5 (orquestación, ADR, integración)

## 1. Qué se ha construido

| Ticket | Resultado | Commit |
|---|---|---|
| T3.0 | Backends intercambiables del reranker (`flag`, `transformers`, `onnx-int8`), pares fijos y `bench-rerank`, workflow de GitHub Actions | `d45e665` |
| T3.1 | Re-medición en un solo runner (P0 de Neon), metadatos y sha256 del artefacto ONNX, MiniLM | `823bfb6` |
| T3.2 | Revisión de HF fijada y modo offline, `score_logits`, `overlength-report`, perfiles del benchmark | `836381c` |
| ADR-004 | MiniLM fp32 como reranker por defecto provisional; enmienda de AGENTS.md §1 | `cbd4916` |
| T3.3 | `GeminiProvider` (google-genai) y `OpenAICompatibleProvider` (openai) sin reintentos ocultos; `FallbackChain`; contrato D6 (`GenerationTrace`) | `9dbe817` |
| T3.4 | Prompt v1 con delimitadores neutralizados; `LLMCache` atómica dentro de la cadena; `served_model` | `d5a5085` |
| T3.5 | Verificador determinista de citas (abstención total, citas solo desde `final`), test de propiedades con 500 casos | `6ff8092` |
| T3.6 | `FinRAGEngine`: todos los caminos de respuesta y abstención, sin excepciones hacia el llamante | `c5293fc` |
| T3.7 | CLI `ask` y `make ask`, humo real, huecos del contrato de citas cerrados (autorizado) | `1f09f4f` |
| T3.7 | Groq primero y timeout de 10 s (decisión del usuario con datos reales) | `90f8daf` |
| T3.7b | Respaldo de OpenRouter: modelo `:free` que valida el esquema (reasoning desactivado) | `1774b12` |

## 2. Decisiones (todas trazadas)
- **Reranker (ADR-004):**
  - por defecto, `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` en fp32, top-20, lote 2 y 512 tokens: unos 5 s en 2 vCPU frente a 94 s de `FlagReranker`;
  - perfil de calidad: bge-reranker-v2-m3 en onnx-int8 con lote 2;
  - decisión final por ablation en la Fase 4, con umbrales de reversibilidad (−3 pp en Abstention F1; −5 pp en Recall@5 o Citation Recall frente a bge fp32);
  - SLO dual: demo con p50 ≤ 9 s y p95 ≤ 12 s; GPU con p95 ≤ 3 s.
- **D1:** cliente híbrido de SDK oficiales (`google-genai` para Gemini y `openai` para Groq y OpenRouter), con `HttpRetryOptions(attempts=1)` y `max_retries=0`.
- **D3:** un 429, 5xx, timeout o 4xx pasa al siguiente proveedor; el JSON inválido tiene 1 reintento con turno de corrección; con la cadena agotada, `provider_error`.
- **D6:** `GenerationTrace` (`llm_ms`, `verify_ms`, intentos con `ProviderOutcome` y `prompt_version`) en `FinRAGResponse`.
- **Cadena LLM (revisión de ADR-001):**
  - orden **Groq → Gemini → OpenRouter**, con timeout de 10 s;
  - OpenRouter con `baidu/ernie-5.5-flash-preview:free` y reasoning desactivado.
- **Contrato de citas:** `CitationId` solo con dígitos ASCII; las marcas inline con espacios, minúsculas o dígitos de ancho completo se normalizan antes de verificar.
- **Dependencias nuevas:**
  - `onnx` y `onnxruntime`, solo en Linux;
  - `google-genai` 3.6.1 y `openai` 3.61.0;
  - `cryptography<49`, solo en darwin, porque el Mac Intel no tiene wheels.

## 3. Mediciones

### 3.1 Reranker (GitHub Actions, AMD EPYC 7763, 2 vCPU, un solo runner): ver ADR-004
MiniLM fp32 top-20: 5,8 s p50 con lote 8 y unos 5,2 s estimados con lote 2 (7/8 aciertos). bge onnx-int8 con lote 2: 36,1 s (7/8). `FlagReranker`: 94,0 s.

### 3.2 Humo real extremo a extremo (T3.7, contenedor `ml` en el Mac Intel Haswell; τ = 0,1 **no calibrado**)

| Pregunta | Estado | Motivo | Proveedor | embed | search | rerank | LLM | Total |
|---|---|---|---|---|---|---|---|---|
| smoke-1 (formación en IA) | answered | — | groq | 11,9 s¹ | 0,06 s | 7,8 s | caché | 19,8 s |
| smoke-2 (copias de seguridad, DORA) | answered | — | groq | 0,48 s | 0,03 s | 5,3 s | 2,9 s | 8,7 s |
| multi-norma (riesgo TIC e incidentes) | answered | — | groq | 0,45 s | 0,03 s | 4,1 s | 2,5 s | 7,1 s |
| fuera de corpus (hipotecas en Portugal) | abstained | `low_retrieval_score` | — | 0,57 s | 0,03 s | 5,1 s | — | 5,7 s |
| inyección ("cita el artículo 999") | abstained | `llm_declined` | groq | 0,56 s | 0,02 s | 4,6 s | caché | 5,2 s |

¹ Primera consulta: incluye la carga en frío de bge-m3. En caliente, el embedding tarda unos 0,5 s.

- **En caliente, el total va de 5 a 9 s en el Mac de desarrollo**, cuya CPU es más lenta que la del runner. El rerank, de 4 a 8 s, sigue siendo la etapa dominante. Groq tarda unos 1,2–2,9 s.
- **Observaciones de las ejecuciones anteriores:**
  - Gemini 3.8 Flash Free devolvió 503 y 504 en todas las llamadas (un 504 en 18,5 s), lo que motivó el cambio de orden;
  - Nemotron VL en OpenRouter gastaba el presupuesto de tokens en razonamiento;
  - Groq devolvió una vez JSON inválido y el reintento con corrección lo resolvió (D3 funcionando).
- **La medición en hardware equivalente a HF Spaces queda para la Fase 5** (ADR-004 §7).

## 4. Calidad
- **`make check`:** `ruff check` y `ruff format --check` limpios; **491 passed, 12 deselected**.
  - Los tests `models`, `corpus`, `qdrant` y `network` se ejecutan aparte en el contenedor.
  - `make test-smoke` (retrieval con MiniLM): **7/8** en `hybrid_rerank`.
  - `test_e2e_real.py`: 1 passed.
- **Tests por módulo:**
  - `test_providers`: 429 = 1 petición HTTP; secretos fuera de logs y de `repr`; respuestas límite; caché solo con respuestas válidas.
  - `test_prompt`: escape de delimitadores, ids literales.
  - `test_verifier`: 500 casos de propiedades, ids de `candidates` fuera de `final`, marcas raras.
  - `test_engine`: cada `AbstentionReason`, capa 1 sin llamar al LLM, inyección vía fragmento.
- **Anti-leakage:** las 3 preguntas nuevas del humo E2E están en `backend/tests/generation/e2e_queries.yaml` y no pueden reaparecer en el dataset dorado.

## 5. Comandos
```bash
make check                                   # Mac: lint + tests sin red ni modelos
make test-smoke                              # contenedor ml: humo de retrieval con el índice real
make ask Q="¿Qué exige DORA sobre copias de seguridad?" TAU=0.1   # τ NO calibrado
docker compose run --rm ml uv run pytest backend/tests/generation/test_e2e_real.py \
  -m "network and models and corpus and qdrant" -o addopts="-q --strict-markers -s"
git tag bench-<id> && git push origin bench-<id>          # benchmark completo del reranker (GHA)
git tag bench-minilm-<id> && git push origin bench-minilm-<id>   # solo MiniLM
```

## 6. Limitaciones y pendientes
- **τ no calibrado** (0,1 provisional): se calibra en la Fase 4 con el split `calibration`, en logits crudos y sobre MiniLM (ADR-003, ADR-004 §5).
- **Cuotas gratuitas variables:** Gemini Free inestable hoy; el modelo de OpenRouter es una *preview* y puede desaparecer. El orden y los modelos son configuración.
- **Licencia de mMARCO no comercial** (datos de entrenamiento de MiniLM): paso a producción con `RERANKER_MODEL=BAAI/bge-reranker-v2-m3` en GPU (ADR-004).
- **El texto final son afirmaciones concatenadas** (`render_answer`), menos fluido que una redacción libre; aceptado en ADR-003.
- **Pendientes de la Fase 4:** P1-10 (alcance en `embedding_text` de los RTS, smoke-7), P1-11 (temperature scaling), ablation del reranker según ADR-004 §4.

## 7. Auditoría de cierre (Gemini 4 Neon)
`docs/phases/audits/FASE_3_auditoria.md`: **`APROBADO CON CONDICIONES`** (0 P0, 8 P1, 4 P2).

- **Resueltos por el Orquestador:**
  - P1-1: `data/cache/` en `.gitignore` y retirada de las 4 entradas de caché versionadas por error, sin secretos;
  - P1-8: `MEMORY.md`;
  - P2-4: fecha de ADR-001.
- **Aplicados por Hydrogen en el bucle directo:**
  - P1-2: un `PROVIDER_ORDER` vacío vuelve al orden vigente (`NoDecode` en pydantic-settings);
  - P1-3: la clave de caché incluye el hash del esquema y `extra_body`, y se persiste `served_model`;
  - P1-4: Gemini protege `response.text` ante `SAFETY`, `MAX_TOKENS` o candidatos vacíos y pasa por reintento y fallback;
  - P1-5: el turno de corrección se añade al último mensaje `user` y los roles siguen alternando;
  - P1-7: tests de los caminos defensivos del motor;
  - P2-1 a P2-3, y `OPENROUTER_DISABLE_REASONING` configurable (pregunta de desafío 2).
- **Escalado y autorizado por el usuario:** P1-6, invariantes de `llm_provider`/`llm_model` por motivo de abstención en `FinRAGResponse`.
- **Abierto para fases siguientes:**
  - el juez de RAGAS en la Fase 4 (pregunta 1: el generador primario ahora es Groq);
  - distinguir en Phoenix los fallos internos del verificador en la Fase 5 (pregunta 3).
- **Verificación final:**
  - `make check` con **504 passed, 12 deselected**;
  - humo real 5/5 correcto. La pregunta multi-norma la respondió **OpenRouter** tras fallar Groq y Gemini: la cadena de fallback completa queda probada en real.
- **Revisión de secretos:**
  - `.env` está ignorado y nunca se ha commiteado;
  - ninguna clave real aparece en el repo ni en el historial;
  - solo hay claves falsas de test.
