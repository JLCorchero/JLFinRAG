# AGENTS.md — FinRAG

Asistente RAG de cumplimiento normativo bancario (AI Act, DORA, MiCA, RTS y Circulares del Banco de España) con citas verificables al artículo y abstención real en dos capas.

## Comandos principales
- `make install` — instala dependencias de backend (`uv`) y frontend (`npm ci`).
- `make check` — lint (`ruff`), formato, suite `pytest`, deriva de contrato OpenAPI ↔ TypeScript, `tsc --noEmit`, Vitest y `npm run build`.
- `make openapi` — regenera `docs/api/openapi.json` y `frontend/src/api/schema.d.ts` si cambia la API pública.
- `docker compose up` — levanta el sistema completo en local a 0 € (Qdrant + FastAPI + UI).

## Estructura
- `backend/src/finrag/` — ingesta HTML/XML (`ingest/`), retrieval híbrido + reranker (`retrieval/`), generación y verificador determinista (`generation/`), contratos Pydantic (`contracts/`) y API FastAPI (`api/`).
- `frontend/` — SPA React + TypeScript + Tailwind (chat, Inspector de Evidencia y vista de Ablation).
- `eval/` — dataset dorado (80 casos: 24 `calibration` / 56 `test`), umbrales (`eval/config/tau.json`) e informes (`eval/reports/ABLATION.md`).
- `docs/adr/` y `docs/corpus/` — decisiones de arquitectura y corpus congelado (`manifest.lock.json`).

## Invariantes del proyecto
- **Reproducibilidad local a 0 €** y cero secretos en Git (`.env.example` como plantilla).
- **Contratos estrictos:** modelos Pydantic `frozen` + `extra="forbid"`; todo cambio en `api/` requiere regenerar `docs/api/openapi.json` y los tipos de `frontend/`.
- **Cero alucinaciones de citas:** el LLM emite solo `status` + `claims` en JSON estricto; el verificador determinista valida cada cita y deriva el texto final.
- **Sin fuga en evaluación:** cualquier umbral (`τ`) se calibra únicamente sobre `calibration`; nunca ajustar parámetros mirando `test`.
- **Idioma:** español en documentación, comentarios y mensajes; inglés en identificadores de código.
