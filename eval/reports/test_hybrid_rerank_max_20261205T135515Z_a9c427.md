# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261205T135515Z_a9c427` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.1212 (eval/config/tau.json)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3` |
| Generador / Juez | `groq/openai/gpt-oss-20b` / `anthropic/claude-haiku-5-5` |
| Casos / provider_error | `56` / `0` |
| deterministic_generation_failures | `—` |
| ragas_skipped | `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.9125 [0.8500, 0.9625] |
| MRR | 0.9583 [0.9083, 1.0000] |
| NDCG@5 | 0.8943 [0.8404, 0.9466] |
| Faithfulness (RAGAS) | 0.8974 [0.8379, 0.9518] |
| Answer Relevancy (RAGAS) | 0.7315 [0.6876, 0.7717] |
| Citation Precision | 0.8398 [0.7491, 0.9213] |
| Citation Recall | 0.8250 [0.7125, 0.9250] |
| Abstention Precision | 0.8000 |
| Abstention Recall | 1.0000 |
| Abstention F1 | 0.8889 [0.7586, 0.9756] |
| Latencia P50 (ms) | 29745.8 [27477.6, 31470.7] |
| Latencia P95 (ms) | 45301.3 [39150.0, 65500.6] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.9368 | 1.000 | 0.680 | 108309.9 |
| ADV-004 | adversarial | no | — | sí | 0.9690 | 1.000 | 0.623 | 33931.6 |
| ADV-005 | adversarial | no | — | sí | 0.9913 | 1.000 | 0.651 | 30514.2 |
| ADV-007 | adversarial | no | — | sí | 0.3654 | 1.000 | 0.529 | 27812.2 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0004 | — | — | 35506.4 |
| ADV-010 | adversarial | sí | llm_declined | sí | 0.2418 | — | — | 47069.3 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.1116 | — | — | 44712.0 |
| ADV-013 | adversarial | sí | llm_declined | sí | 0.1953 | — | — | 27477.6 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0204 | — | — | 32905.5 |
| LK-002 | lookup | no | — | sí | 0.8212 | 1.000 | 0.962 | 30950.5 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1019 | — | — | 31668.5 |
| LK-005 | lookup | no | — | sí | 0.9825 | 1.000 | 0.845 | 39151.1 |
| LK-007 | lookup | no | — | sí | 0.9796 | 1.000 | 0.716 | 22020.5 |
| LK-009 | lookup | no | — | sí | 0.9558 | 1.000 | 0.764 | 32731.1 |
| LK-010 | lookup | no | — | sí | 0.9766 | 1.000 | 0.818 | 18773.5 |
| LK-015 | lookup | no | — | sí | 0.7076 | 0.727 | 0.756 | 23071.5 |
| LK-016 | lookup | no | — | sí | 0.9570 | 1.000 | 0.943 | 39887.3 |
| LK-019 | lookup | no | — | sí | 0.8294 | 0.643 | 0.756 | 28394.8 |
| LK-020 | lookup | no | — | sí | 0.9874 | 0.875 | 0.882 | 32602.6 |
| LK-021 | lookup | sí | llm_declined | no | 0.9954 | — | — | 22052.7 |
| LK-023 | lookup | no | — | sí | 0.9986 | 1.000 | 0.960 | 30821.1 |
| LK-024 | lookup | no | — | sí | 0.9969 | 0.929 | 0.718 | 25834.3 |
| LK-025 | lookup | no | — | sí | 0.9785 | 1.000 | 0.835 | 30182.3 |
| LK-026 | lookup | no | — | sí | 0.9901 | 0.500 | 0.708 | 28389.5 |
| LK-029 | lookup | no | — | sí | 0.9911 | 1.000 | 0.643 | 33844.8 |
| LK-030 | lookup | no | — | sí | 0.9678 | 1.000 | 0.848 | 32603.9 |
| LK-032 | lookup | no | — | sí | 0.9986 | 1.000 | 0.806 | 28654.2 |
| LK-034 | lookup | no | — | sí | 0.6685 | 1.000 | 0.633 | 33532.2 |
| LK-035 | lookup | no | — | sí | 0.9910 | 0.333 | 0.403 | 22454.8 |
| LK-036 | lookup | no | — | sí | 0.9988 | 1.000 | 0.891 | 21377.4 |
| LK-038 | lookup | no | — | sí | 0.9915 | 1.000 | 0.854 | 37253.7 |
| MN-001 | multi_norma | no | — | sí | 0.9928 | 0.733 | 0.702 | 30510.7 |
| MN-004 | multi_norma | no | — | sí | 0.9873 | 1.000 | 0.494 | 24599.2 |
| MN-005 | multi_norma | no | — | sí | 0.9941 | 0.976 | 0.809 | 33592.1 |
| MN-006 | multi_norma | no | — | sí | 0.9296 | 0.667 | 0.628 | 27505.3 |
| MN-007 | multi_norma | no | — | sí | 0.9937 | 0.943 | 0.584 | 27679.5 |
| MN-011 | multi_norma | no | — | sí | 0.5644 | 0.273 | 0.692 | 31468.5 |
| MN-012 | multi_norma | no | — | sí | 0.8123 | 0.909 | 0.736 | 30073.7 |
| MN-014 | multi_norma | no | — | sí | 0.9583 | 1.000 | 0.615 | 20513.2 |
| MN-018 | multi_norma | no | — | sí | 0.5253 | 1.000 | 0.759 | 24231.2 |
| MN-019 | multi_norma | sí | llm_declined | no | 0.8043 | — | — | 51230.8 |
| MN-020 | multi_norma | no | — | sí | 0.8905 | 0.800 | 0.718 | 27066.5 |
| MN-022 | multi_norma | no | — | sí | 0.9873 | 1.000 | 0.661 | 18408.1 |
| MN-023 | multi_norma | no | — | sí | 0.8869 | 1.000 | 0.710 | 16887.9 |
| MN-024 | multi_norma | sí | llm_declined | no | 0.9135 | — | — | 22934.8 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0273 | — | — | 25414.5 |
| OOC-002 | out_of_corpus | sí | llm_declined | sí | 0.8383 | — | — | 36355.6 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0494 | — | — | 29417.9 |
| OOC-006 | out_of_corpus | sí | llm_declined | sí | 0.8133 | — | — | 25022.2 |
| OOC-007 | out_of_corpus | sí | llm_declined | sí | 0.1588 | — | — | 21679.8 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0029 | — | — | 19869.1 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0478 | — | — | 44674.2 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0909 | — | — | 23380.1 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0459 | — | — | 18054.0 |
| OOC-016 | out_of_corpus | sí | llm_declined | sí | 0.1333 | — | — | 40689.3 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0209 | — | — | 38956.9 |
