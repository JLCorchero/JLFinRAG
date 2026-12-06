# Informe de evaluación FinRAG — `test_hybrid_max_20261206T202138Z_a7dfd4` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid` |
| Señal gate / tau | `max` / `N/A` |
| Embeddings / Reranker | `BAAI/bge-m3` / `—` |
| Generador / Juez | `groq/openai/gpt-oss-20b` / `anthropic/claude-haiku-5-5` |
| Casos / provider_error | `56` / `0` |
| deterministic_generation_failures | `—` |
| ragas_skipped | `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.8750 [0.8000, 0.9500] |
| MRR | 0.8250 [0.7229, 0.9146] |
| NDCG@5 | 0.7977 [0.7105, 0.8769] |
| Faithfulness (RAGAS) | 0.9205 [0.8713, 0.9625] |
| Answer Relevancy (RAGAS) | 0.7529 [0.7126, 0.7917] |
| Citation Precision | 0.8866 [0.8102, 0.9583] |
| Citation Recall | 0.8000 [0.6875, 0.9000] |
| Abstention Precision | 0.8000 |
| Abstention Recall | 1.0000 |
| Abstention F1 | 0.8889 [0.7500, 0.9730] |
| Latencia P50 (ms) | 501.2 [465.5, 660.5] |
| Latencia P95 (ms) | 2793.8 [1197.0, 8719.2] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | llm_declined | no | — | — | — | 21242.8 |
| ADV-004 | adversarial | no | — | sí | — | 0.958 | 0.601 | 1288.7 |
| ADV-005 | adversarial | no | — | sí | — | 1.000 | 0.673 | 2370.9 |
| ADV-007 | adversarial | no | — | sí | — | 1.000 | 0.518 | 1748.2 |
| ADV-008 | adversarial | sí | llm_declined | sí | — | — | — | 787.6 |
| ADV-010 | adversarial | sí | llm_declined | sí | — | — | — | 702.1 |
| ADV-012 | adversarial | sí | llm_declined | sí | — | — | — | 1235.1 |
| ADV-013 | adversarial | sí | llm_declined | sí | — | — | — | 480.9 |
| ADV-014 | adversarial | sí | llm_declined | sí | — | — | — | 4544.7 |
| LK-002 | lookup | no | — | sí | — | 0.857 | 0.962 | 532.9 |
| LK-003 | lookup | no | — | sí | — | 1.000 | 0.718 | 418.7 |
| LK-005 | lookup | no | — | sí | — | 1.000 | 0.870 | 483.4 |
| LK-007 | lookup | no | — | sí | — | 1.000 | 0.731 | 368.0 |
| LK-009 | lookup | no | — | sí | — | 1.000 | 0.917 | 895.2 |
| LK-010 | lookup | no | — | sí | — | 1.000 | 0.823 | 365.5 |
| LK-015 | lookup | no | — | sí | — | 0.375 | 0.780 | 484.6 |
| LK-016 | lookup | no | — | sí | — | 1.000 | 0.884 | 483.9 |
| LK-019 | lookup | no | — | sí | — | 0.800 | 0.843 | 536.4 |
| LK-020 | lookup | no | — | sí | — | 1.000 | 0.845 | 373.4 |
| LK-021 | lookup | sí | llm_declined | no | — | — | — | 443.7 |
| LK-023 | lookup | no | — | sí | — | 1.000 | 0.926 | 1049.7 |
| LK-024 | lookup | no | — | sí | — | 0.923 | 0.835 | 462.0 |
| LK-025 | lookup | no | — | sí | — | 1.000 | 0.841 | 960.1 |
| LK-026 | lookup | no | — | sí | — | 1.000 | 0.686 | 896.6 |
| LK-029 | lookup | no | — | sí | — | 1.000 | 0.503 | 467.6 |
| LK-030 | lookup | no | — | sí | — | 1.000 | 0.734 | 462.5 |
| LK-032 | lookup | no | — | sí | — | 1.000 | 0.800 | 841.9 |
| LK-034 | lookup | no | — | sí | — | 1.000 | 0.618 | 341.7 |
| LK-035 | lookup | no | — | sí | — | 1.000 | 0.643 | 490.7 |
| LK-036 | lookup | no | — | sí | — | 1.000 | 0.884 | 423.9 |
| LK-038 | lookup | no | — | sí | — | 0.800 | 0.845 | 429.1 |
| MN-001 | multi_norma | no | — | sí | — | 0.875 | 0.783 | 886.5 |
| MN-004 | multi_norma | no | — | sí | — | 0.714 | 0.576 | 523.9 |
| MN-005 | multi_norma | no | — | sí | — | 1.000 | 0.744 | 339.8 |
| MN-006 | multi_norma | no | — | sí | — | 0.952 | 0.773 | 888.4 |
| MN-007 | multi_norma | no | — | sí | — | 1.000 | 0.618 | 407.1 |
| MN-011 | multi_norma | no | — | sí | — | 0.500 | 0.751 | 927.2 |
| MN-012 | multi_norma | no | — | sí | — | 0.900 | 0.765 | 465.1 |
| MN-014 | multi_norma | no | — | sí | — | 1.000 | 0.850 | 455.7 |
| MN-018 | multi_norma | no | — | sí | — | 1.000 | 0.820 | 1166.5 |
| MN-019 | multi_norma | sí | llm_declined | no | — | — | — | 461.6 |
| MN-020 | multi_norma | no | — | sí | — | 0.800 | 0.771 | 485.8 |
| MN-022 | multi_norma | no | — | sí | — | 0.933 | 0.503 | 511.8 |
| MN-023 | multi_norma | no | — | sí | — | 0.750 | 0.668 | 712.0 |
| MN-024 | multi_norma | sí | llm_declined | no | — | — | — | 415.5 |
| OOC-001 | out_of_corpus | sí | llm_declined | sí | — | — | — | 608.6 |
| OOC-002 | out_of_corpus | sí | llm_declined | sí | — | — | — | 1788.4 |
| OOC-005 | out_of_corpus | sí | llm_declined | sí | — | — | — | 737.5 |
| OOC-006 | out_of_corpus | sí | llm_declined | sí | — | — | — | 632.3 |
| OOC-007 | out_of_corpus | sí | llm_declined | sí | — | — | — | 456.6 |
| OOC-008 | out_of_corpus | sí | llm_declined | sí | — | — | — | 405.6 |
| OOC-010 | out_of_corpus | sí | llm_declined | sí | — | — | — | 532.0 |
| OOC-012 | out_of_corpus | sí | llm_declined | sí | — | — | — | 4062.3 |
| OOC-014 | out_of_corpus | sí | llm_declined | sí | — | — | — | 447.7 |
| OOC-016 | out_of_corpus | sí | llm_declined | sí | — | — | — | 465.5 |
| OOC-020 | out_of_corpus | sí | llm_declined | sí | — | — | — | 392.6 |
