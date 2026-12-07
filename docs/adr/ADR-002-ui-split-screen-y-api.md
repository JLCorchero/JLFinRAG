# ADR-002 — Interfaz Split-Screen (Vite + React + TS + Tailwind + shadcn/ui) y API FastAPI

- **Estado:** Aceptado (Fase 0, 2026-11-30) · revisado tras la auditoría y la re-auditoría de Gemini 4 Neon
- **Implementación:** Fase 5

## Contexto
AGENTS.md §1.6 prohíbe Streamlit y exige una UI de nivel producto (estética LegalTech tipo Harvey /
Perplexity) que haga visible la trazabilidad: citas clicables, texto literal del artículo y la traza de
retrieval frente a τ. Un revisor técnico debe poder auditar una respuesta en segundos.

## Decisión

### Frontend
- **Vite + React + TypeScript (strict) + Tailwind CSS + shadcn/ui** en `/frontend`.
- **Tipos generados desde OpenAPI** (`openapi-typescript` sobre `/openapi.json` de FastAPI): los
  contratos Pydantic son la única fuente de verdad; prohibido duplicar tipos a mano.
- **Layout Split-Screen:**
  - **Izquierda — Chat normativo:** filtros por norma (`QueryFilters.normas`), prompts de ejemplo
    (incluido un caso trampa fuera de corpus y uno de prompt injection), citas inline clicables
    `[DORA · Art. 19.4]` (`LegalChunk.citation_label`) y un estado de abstención visualmente
    diferenciado que muestra el motivo (`AbstentionReason`) — no un mensaje de error genérico.
    La respuesta se pinta a partir de `claims` verificados, cada uno con sus chips de cita (ADR-003 §3).
    El campo `answer` es su versión en texto plano.
  - **Derecha — Inspector de Evidencia:** texto literal del fragmento citado, enlace a EUR-Lex/BOE
    (`url_oficial`), jerarquía (título/capítulo/sección) y la **traza de retrieval**: rank y score
    denso, disperso, RRF y reranker de cada candidato, con la línea de τ dibujada y el resultado del
    gate (`RetrievalTrace`).
  - **Pestaña Métricas & Ablation:** tabla y gráficos alimentados por `GET /api/eval/summary`
    (`EvalReport[]`), nunca con números hardcodeados.
- **Respuesta no streaming en v1:** el verificador post-LLM necesita el JSON completo antes de mostrar
  nada; mostrar tokens y luego retirarlos por fallo de verificación sería peor UX y engañoso.

### API (FastAPI)
| Endpoint | Entrada | Salida |
| :--- | :--- | :--- |
| `POST /api/query` | `QueryRequest {query, filters?, mode?}` | `FinRAGResponse` |
| `GET /api/health` | — | `HealthResponse` (Qdrant, nº de puntos, modelos y proveedor LLM activo) |
| `GET /api/eval/summary` | — | `list[AblationRow]` desde el manifiesto del ablation (**sustituido por ADR-005 D2**) |

### Despliegue (coste 0 €)
> **Sustituido por ADR-006 (2026-12-07):** los Spaces Docker de HF ya exigen plan de pago; la demo pública es
> estática con respuestas grabadas y el sistema completo se ejecuta en local con `docker compose`.

- Backend + frontend estático servidos desde **un único contenedor en Hugging Face Spaces (Docker)**:
  evita CORS y un segundo proveedor. Cloudflare Pages queda como alternativa si el Space es lento al
  servir estáticos.

## Alternativas descartadas
- **Streamlit / Gradio:** prohibido por AGENTS.md; además limita el diseño del inspector.
- **Next.js:** SSR innecesario para una SPA tras una API; añade complejidad de despliegue.
- **Streaming SSE en v1:** incompatible con la verificación determinista previa a mostrar la respuesta.

## Consecuencias
- (+) Contrato tipado de punta a punta (Pydantic → OpenAPI → TypeScript).
- (+) El inspector convierte la trazabilidad en la feature principal del portfolio.
- (−) Sin streaming, la latencia percibida es mayor → skeletons y estado de progreso por etapa.
- (−) Un solo contenedor acopla el ciclo de despliegue de front y back (aceptable para un MVP).
