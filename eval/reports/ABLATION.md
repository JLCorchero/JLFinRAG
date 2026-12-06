# Ablation Study — FinRAG

## Nivel A

| Fila | Etiqueta | run_id | Modo | Reranker / Backend | τ | Generador | Juez | git_sha | Recall@5 [IC95] | MRR | NDCG@5 | Abstention F1 [IC95] | P50 (ms) | P95 (ms) | Nota |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `A1` | Dense solo (bge-m3) | `test_dense_max_20261203T201347Z_687106` | `dense` | — | — | — | — | — | 0.8375 [0.7250, 0.9250] | 0.8175 | 0.7918 | 0.0000 [0.0000, 0.0000] | 526.3 | 1578.1 | Sin gate τ: nunca se abstiene, por eso Abstention F1 = 0 |
| `A2` | Híbrido dense+sparse RRF | `test_hybrid_max_20261203T201440Z_920565` | `hybrid` | — | — | — | — | — | 0.8750 [0.8000, 0.9500] | 0.8250 | 0.7977 | 0.0000 [0.0000, 0.0000] | 515.7 | 1972.4 | Sin gate τ: nunca se abstiene, por eso Abstention F1 = 0 |
| `A3` | Híbrido + MiniLM fp32 (perfil rápido) | `test_hybrid_rerank_max_20261203T201706Z_46c1f5` | `hybrid_rerank` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | 0.2765 | — | — | — | 0.8750 [0.8000, 0.9378] | 0.8167 | 0.7963 | 0.7568 [0.5714, 0.8966] | 2030.0 | 3374.8 | Repetición determinista: test_hybrid_rerank_max_20261203T201930Z_581940 (0 diferencias) |
| `A4` | Híbrido + bge-reranker-v2-m3 onnx-int8 (por defecto) | `test_hybrid_rerank_max_20261203T203742Z_2922ed` | `hybrid_rerank` | `BAAI/bge-reranker-v2-m3` | 0.1212 | — | — | — | 0.9250 [0.8625, 0.9750] | 0.9625 | 0.9021 | 0.7692 [0.5455, 0.9333] | 18350.6 | 28337.0 | Configuración servida |
| `A5` | Híbrido + bge-reranker-v2-m3 fp32 (techo) | `test_hybrid_rerank_max_20261203T205425Z_69b30b` | `hybrid_rerank` | `BAAI/bge-reranker-v2-m3` | 0.1212 | — | — | — | 0.9125 [0.8500, 0.9625] | 0.9583 | 0.8943 | 0.7407 [0.5000, 0.9091] | 16892.7 | 20321.8 | Referencia de calidad de ADR-004 §4 |
| `A6` | A3 + ámbito RTS indexado (P1-10) | `test_hybrid_rerank_max_20261203T205713Z_688398` | `hybrid_rerank` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | 0.2765 | — | — | — | 0.8625 [0.7750, 0.9375] | 0.8375 | 0.8047 | 0.7568 [0.5714, 0.8966] | 2267.4 | 4641.6 | Resultado negativo: no adoptado |

## Nivel B

| Fila | Etiqueta | run_id | Modo | Reranker / Backend | τ | Generador | Juez | git_sha | Recall@5 | Citation Prec. | Citation Rec. | Abstention F1 | Faithfulness | Answer Rel. | P50 (ms) | P95 (ms) | det_gen_failures | Nota |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `B1` | Dense solo | `test_dense_max_20261205T150030Z_24af7f` | `dense` | — | — | `groq:openai/gpt-oss-20b` | `anthropic:claude-haiku-5-5` | — | 0.8375 | 0.8717 | 0.7750 | 0.8205 | 0.9454 | 0.7536 | 3697.5 | 7357.4 | — | Sin reranker ni gate τ |
| `B2` | Híbrido RRF | `test_hybrid_max_20261206T202138Z_a7dfd4` | `hybrid` | — | — | `groq:openai/gpt-oss-20b` | `anthropic:claude-haiku-5-5` | — | 0.8750 | 0.8866 | 0.8000 | 0.8889 | 0.9205 | 0.7529 | 501.2 | 2793.8 | — | Sin reranker ni gate τ |
| `B3` | Híbrido + MiniLM fp32 | `test_hybrid_rerank_max_20261203T221515Z_84690d` | `hybrid_rerank` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | 0.2765 | `groq:openai/gpt-oss-20b` | `anthropic:claude-haiku-5-5` | — | 0.8750 | 0.8272 | 0.6625 | 0.7619 | 0.9551 | 0.7263 | 1876.9 | 3238.3 | — | P50 dominado por la caché del LLM |
| `B4` | Híbrido + bge onnx-int8 (por defecto) | `test_hybrid_rerank_max_20261204T065709Z_1614ae` | `hybrid_rerank` | `BAAI/bge-reranker-v2-m3` | 0.1212 | `groq:openai/gpt-oss-20b` | `anthropic:claude-haiku-5-5` | — | 0.9250 | 0.8467 | 0.8250 | 0.8649 | 0.9068 | 0.7418 | 16617.1 | 26727.2 | — | Configuración servida |
| `B5` | Híbrido + bge fp32 | `test_hybrid_rerank_max_20261205T135515Z_a9c427` | `hybrid_rerank` | `BAAI/bge-reranker-v2-m3` | 0.1212 | `groq:openai/gpt-oss-20b` | `anthropic:claude-haiku-5-5` | — | 0.9125 | 0.8398 | 0.8250 | 0.8889 | 0.8974 | 0.7315 | 29745.8 | 45301.3 | — | Citation Recall igual a int8: se confirma int8 (ADR-004) |

## Notas metodológicas

- Split `test` de golden_v1 (56 casos); τ calibrado por reranker y backend solo en `calibration` (24 casos) y congelado en `eval/config/tau.json`. Ningún hiperparámetro se eligió mirando `test`.
- Recuperación determinista desde T4.8a (desempate de RRF en Python por (-rrf_score, min_branch_rank, chunk_id); hilos de torch fijos): dos pasadas de A3 dan 0 diferencias.
- Nivel A: recuperación y abstención de capa 1 (gate τ previo al LLM). Nivel B: extremo a extremo con el generador Groq `openai/gpt-oss-20b` (temperature 0, JSON schema estricto) y el juez RAGAS Claude Haiku 5.5.
- El juez Claude Haiku 5.5 es una excepción solo de evaluación (< 1 $, autorizada por el usuario). El producto y su despliegue siguen a 0 €. Alternativa gratuita documentada: Groq `qwen/qwen3.8-27b`.
- IC95 por bootstrap. Con unos 20 casos de abstención, 1 caso equivale aproximadamente a 3 pp de Abstention F1.
- Latencias en un Mac Intel (CPU) dentro del contenedor `ml`; en el nivel B incluyen los aciertos de caché del LLM. La latencia de producción se mide en la Fase 5 (HF Spaces, 2 vCPU).
- Decisión (ADR-004, revisión de la Fase 4): bge-reranker-v2-m3 onnx-int8 por defecto (τ 0,1212). MiniLM cae −10 pp en Abstention F1 extremo a extremo y −16 pp en Citation Recall, por encima de los umbrales fijados antes de ver los números.
- Los informes de antes de T4.8d no registran `git_sha` (el contenedor no tenía git). Commits de referencia: nivel A en b68dc97, B3 en be9dbc1 y B4 en 3a9c1d4.
- El contrato EvalReport no registra el backend del reranker. A4/B4 (onnx-int8) y A5/B5 (fp32, transformers) se distinguen por la etiqueta y por el τ propio de cada backend en `eval/config/tau.json`. Candidato a añadir al contrato en la Fase 5.
