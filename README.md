# FinRAG — asistente de cumplimiento normativo con citas verificables

[![Check](https://github.com/JLCorchero/JLFinRAG/actions/workflows/check.yml/badge.svg)](https://github.com/JLCorchero/JLFinRAG/actions/workflows/check.yml)

RAG sobre normativa bancaria europea y española que **solo responde cuando puede citar el artículo exacto** y que
**dice "No lo sé"** cuando el corpus no lo respalda. Cada afirmación lleva su cita (`[DORA · Art. 19.4]`), un
verificador determinista comprueba que la cita existe en lo recuperado y la UI muestra el texto literal del artículo y
la traza de recuperación.

**Demo:** [huggingface.co/spaces/JLCorchero/finrag](https://huggingface.co/spaces/JLCorchero/finrag) (ejemplos
verificados instantáneos + consultas libres en vivo, ~22 s en 2 vCPU) · Ejecución local completa a 0 € con
`docker compose` ([más abajo](#ejecución-local-0-)).

![FinRAG — Chat normativo e Inspector de Evidencia](docs/assets/finrag-demo.png)

## El problema

En banca regulada, una respuesta sin fuente o inventada es peor que ninguna. Un LLM genérico mezcla normas, cita
artículos que no existen y contesta con seguridad a preguntas fuera de su alcance. FinRAG ataca las tres cosas:
recuperación precisa por artículo, citas comprobadas mecánicamente y abstención en dos capas.

**Corpus (10 documentos oficiales, HTML/XML de EUR-Lex y BOE):** Reglamento de IA (UE) 2024/1689, DORA (UE) 2022/2554,
MiCA (UE) 2023/1114, los RTS de DORA sobre riesgo TIC, incidentes y contratos TIC, el RTS de MiCA sobre autorización
de CASP y las Circulares 2/2016, 5/2012 y 1/2026 del Banco de España. Catálogo en
[`docs/corpus/catalog.yaml`](docs/corpus/catalog.yaml).

## Arquitectura

```mermaid
flowchart LR
    Q[Pregunta] --> E[bge-m3<br/>dense + sparse]
    E --> S[Qdrant<br/>búsqueda híbrida RRF<br/>top-10]
    S --> R[Reranker<br/>bge-reranker-v2-m3<br/>ONNX INT8]
    R --> G1{max score ≥ τ?}
    G1 -- no --> A1[No lo sé<br/>sin llamar al LLM]
    G1 -- sí --> L[LLM temperature 0<br/>JSON estricto: claims + citation_ids]
    L --> V{Verificador<br/>determinista}
    V -- cita inexistente<br/>o claim sin respaldo --> A2[No lo sé]
    V -- ok --> OK[Respuesta construida<br/>desde los claims verificados]
```

- **Ingesta y chunking por artículo:** parser estructural del HTML/XML oficial que conserva la jerarquía (`norma`,
  título, capítulo, sección, artículo, apartado, URL oficial). 1.688 chunks; se indexan 1.523 (los 165 considerandos
  no vinculantes quedan fuera).
- **Recuperación:** `BAAI/bge-m3` (dense + sparse) en Qdrant con fusión RRF nativa y filtros por norma; reranker
  cross-encoder local `BAAI/bge-reranker-v2-m3` exportado a ONNX INT8 (ADR-004).
- **Abstención en dos capas (ADR-003):**
  - Capa 1, antes del LLM: si la mejor puntuación del reranker no supera τ (calibrado con validación cruzada solo en
    el split de calibración), responde "No lo sé" sin gastar una llamada.
  - Capa 2, después: el LLM devuelve solo `claims[{text, citation_ids}]`, sin texto libre. Si alguna cita no está en
    lo recuperado o algún claim queda sin respaldo, la respuesta se degrada a abstención. El campo `answer` se
    construye de forma determinista a partir de los claims verificados.
- **Generación:** cadena de proveedores intercambiable (Groq `openai/gpt-oss-20b` en la demo, con Gemini y OpenRouter
  como alternativas), `temperature=0` y salidas estructuradas.
- **API y UI:** FastAPI + Pydantic v2 con contrato OpenAPI congelado y tipos del frontend generados a partir de él.
  React + Vite + TypeScript + Tailwind + shadcn/ui en pantalla dividida: chat con citas clicables a la izquierda e
  **Inspector de Evidencia** a la derecha (texto literal, enlace a EUR-Lex/BOE y puntuaciones dense/sparse/RRF/reranker
  frente a τ), más una pestaña con el ablation study servida por el backend.
- **Observabilidad:** spans de OpenTelemetry por etapa (`stage.retrieval`, `stage.rerank`, `stage.gate`, `stage.llm`,
  `stage.verifier`) visibles en Arize Phoenix local.

## Resultados

Split `test` del dataset dorado (56 casos de 80: lookup exacto, cruce multi-norma, fuera de corpus y adversariales con
prompt injection). Ningún hiperparámetro se eligió mirando `test`. Tabla completa, intervalos de confianza y notas en
[`eval/reports/ABLATION.md`](eval/reports/ABLATION.md).

**Recuperación y abstención de capa 1 (nivel A):**

| Configuración | Recall@5 | MRR | NDCG@5 | Abstention F1 |
|---|:---:|:---:|:---:|:---:|
| Dense solo | 0,838 | 0,818 | 0,792 | — (no se abstiene) |
| Híbrido dense + sparse RRF | 0,875 | 0,825 | 0,798 | — (no se abstiene) |
| Híbrido + MiniLM (perfil rápido) | 0,875 | 0,817 | 0,796 | 0,757 |
| **Híbrido + bge-reranker ONNX INT8 (servida)** | **0,925** | **0,963** | **0,902** | **0,769** |

**Extremo a extremo (nivel B, juez RAGAS Claude Haiku 5.5):**

| Configuración | Citation Precision | Citation Recall | Faithfulness | Abstention F1 |
|---|:---:|:---:|:---:|:---:|
| Dense solo | 0,872 | 0,775 | 0,945 | 0,821 |
| Híbrido RRF | 0,887 | 0,800 | 0,921 | 0,889 |
| Híbrido + MiniLM | 0,827 | 0,663 | 0,955 | 0,762 |
| **Híbrido + bge ONNX INT8 (servida)** | **0,847** | **0,825** | **0,907** | **0,865** |

Lectura honesta: el reranker bge es lo que más mejora la recuperación (+5 pp de Recall@5 y +14 pp de MRR sobre el
híbrido) y es el único que mantiene el Citation Recall. Con unos 20 casos de abstención, 1 caso mueve ~3 pp de
Abstention F1, así que las diferencias pequeñas entre filas no son significativas.

**Latencia de la demo** (HF Space `cpu-basic`, 2 vCPU, 56 consultas de `test` en serie; 2 de ellas salieron de la
caché del LLM porque se habían lanzado antes como prueba;
[informe](eval/reports/latency_space_bge-int8_k10_20261207.json)): p50 21,9 s y p95 24,9 s, dentro del SLO
(p50 ≤ 25 s, p95 ≤ 35 s). Casi todo es la capa 1 en CPU (p50 20,8 s); el LLM aporta ~1,2 s.

## Decisiones clave

| ADR | Decisión |
|---|---|
| [ADR-001](docs/adr/ADR-001-stack-rag-coste-cero.md) | Stack a coste 0 €: modelos locales, Qdrant, proveedores LLM gratuitos |
| [ADR-002](docs/adr/ADR-002-ui-split-screen-y-api.md) | UI en pantalla dividida con Inspector de Evidencia (sin Streamlit) |
| [ADR-003](docs/adr/ADR-003-citas-abstencion-y-evaluacion.md) | Claims con citas en JSON estricto, verificador determinista, calibración de τ y protocolo de evaluación |
| [ADR-004](docs/adr/ADR-004-reranker-backend-y-latencia.md) | bge-reranker en ONNX INT8: misma calidad que fp32 con menos latencia; regla de latencia prerregistrada |
| [ADR-005](docs/adr/ADR-005-api-observabilidad-y-frontend-fase-5.md) | API FastAPI, contrato OpenAPI congelado, OpenTelemetry y frontend React |
| [ADR-006](docs/adr/ADR-006-despliegue-demo-y-ci.md) | Demo en HF Spaces con tope de gasto, límite por IP, CI y ejecución local a 0 € |

## Ingeniería

- **SDD + TDD:** cada ticket parte de criterios de aceptación; primero se commitean los tests en rojo y después la
  implementación (dos commits por ticket, verificables con `git log`).
- **`make check`:** `ruff`, `pytest` (> 790 tests de backend), deriva de tipos OpenAPI, `tsc --noEmit`, Vitest (70 tests)
  y `npm run build`. Se ejecuta en GitHub Actions en cada push y PR, junto con el build de la imagen.
- **Reproducibilidad:** recuperación determinista (desempate fijo en RRF, hilos fijos), τ congelado en
  [`eval/config/tau.json`](eval/config/tau.json), informes de evaluación con `git_sha` y `dataset_version`, y un test
  que comprueba que la configuración servida coincide con la fila publicada.
- **Seguridad de la demo:** 4 consultas/min por IP y 150/día en total (429 con `Retry-After`), sin IPs ni consultas en
  los logs, sin `dangerouslySetInnerHTML`, enlaces externos solo `http(s)` y escaneo de secretos con gitleaks sobre
  todo el historial.

## Coste real

| Concepto | Coste |
|---|---|
| Ejecución local completa | 0 € |
| Demo: HF PRO (Space Docker `cpu-basic`) | 9 $/mes |
| Qdrant Cloud Free (1 GB) | 0 € |
| LLM de la demo: Groq (capa gratuita) | 0 € |
| Evaluación: juez RAGAS Claude Haiku 5.5 (puntual, solo evaluación) | < 1 $ |

## Ejecución local (0 €)

Requisitos: Docker, [`uv`](https://docs.astral.sh/uv/), Node 26 y una clave gratuita de Groq.

```bash
cp .env.example .env            # añade GROQ_API_KEY; deja QDRANT_URL comentada para usar el Qdrant local
make install                    # dependencias de Python y del frontend
make qdrant-up ml-build         # Qdrant local y contenedor con los modelos
make ingest                     # descarga el corpus oficial y lo trocea por artículo
# Reranker ONNX INT8 calibrado (si falta, se exporta al arrancar, pero necesita bastante RAM):
uv run hf download JLCorchero/bge-reranker-v2-m3-onnx-int8 --revision c92dcdeab75fffba9bbdb773ef3c30e658bd7e68 \
    --local-dir data/models/onnx/bge-reranker-v2-m3-int8
make index                      # embeddings + indexación híbrida en Qdrant
make app-build app-up           # API + UI en http://localhost:8000
```

Evaluación y ablation: `make eval ARGS="--split test --mode hybrid_rerank --tau-file eval/config/tau.json"` y
`make ablation`. El despliegue de la demo está en [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).

## Limitaciones conocidas

- **Latencia de ~22 s en CPU:** el reranker cross-encoder domina el tiempo. Es aceptable para una demo de consulta
  normativa, no para un chat interactivo; con GPU o un reranker más pequeño baja mucho, pero MiniLM perdía 16 pp de
  Citation Recall.
- **Corpus cerrado de 10 documentos:** fuera de él, el sistema se abstiene por diseño. Las versiones consolidadas y los
  cambios normativos posteriores no se actualizan solos.
- **Dataset dorado pequeño:** 80 casos (56 en `test`), redactados con ayuda de LLM y revisados a mano; los intervalos de
  confianza son anchos, sobre todo en abstención.
- **Juez RAGAS LLM:** Faithfulness y Answer Relevancy dependen del juez; por eso las métricas de citas y abstención,
  que son deterministas, pesan más en las decisiones.
- **Generador conservador:** `openai/gpt-oss-20b` rechaza algunas preguntas contestables (`llm_declined`), lo que
  penaliza la Abstention F1. No se pudo comparar con Gemini: su capa gratuita devolvió 429 en toda la evaluación.
- **Servicios gratuitos con caducidad:** Qdrant Cloud Free suspende el clúster tras una semana sin uso (lo evita un
  ping semanal en GitHub Actions) y GitHub desactiva los workflows programados tras 60 días sin actividad en el repo.
- **No es asesoramiento jurídico:** es una herramienta de consulta con trazabilidad, no un sustituto de la revisión
  profesional.
- **Demo con límites:** consultas limitadas por IP y por día, y el Space se duerme tras 48 h sin uso (el primer
  arranque tarda unos minutos).

## Estructura

```
backend/src/finrag/   ingest · retrieval · generation · api · contracts · demo
frontend/             React + Vite + TypeScript + Tailwind + shadcn/ui
eval/                 dataset dorado, calibración de τ, runner, ablation e informes
docs/                 ADRs, corpus, contrato OpenAPI y entregables por fase
docker/  scripts/     imagen única de despliegue y script del Space
```

## Licencia

Código bajo licencia [MIT](LICENSE). Los textos normativos del corpus son documentos oficiales de EUR-Lex y del BOE,
sujetos a sus propias condiciones de reutilización; el ONNX del reranker hereda la licencia Apache-2.0 de
`BAAI/bge-reranker-v2-m3`.
