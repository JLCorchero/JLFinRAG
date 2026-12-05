# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T221515Z_84690d` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.2765 (eval/config/tau.json)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` |
| Generador / Juez | `groq/openai/gpt-oss-20b` / `anthropic/claude-haiku-5-5` |
| Casos / provider_error | `56` / `0` |
| deterministic_generation_failures | `—` |
| ragas_skipped | `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.8750 [0.8000, 0.9378] |
| MRR | 0.8167 [0.7167, 0.9083] |
| NDCG@5 | 0.7963 [0.7070, 0.8765] |
| Faithfulness (RAGAS) | 0.9551 [0.9137, 0.9838] |
| Answer Relevancy (RAGAS) | 0.7263 [0.6829, 0.7639] |
| Citation Precision | 0.8272 [0.7128, 0.9250] |
| Citation Recall | 0.6625 [0.5250, 0.7875] |
| Abstention Precision | 0.6154 |
| Abstention Recall | 1.0000 |
| Abstention F1 | 0.7619 [0.5882, 0.8936] |
| Latencia P50 (ms) | 1876.9 [1821.2, 2075.1] |
| Latencia P95 (ms) | 3238.3 [2978.9, 6691.5] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 14924.7 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 1897.5 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 1963.8 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 1821.5 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 1625.0 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 2894.5 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 1445.0 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 3129.1 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1555.8 |
| LK-002 | lookup | no | — | sí | 0.5258 | 1.000 | 0.866 | 2188.8 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 1536.4 |
| LK-005 | lookup | no | — | sí | 0.9566 | 1.000 | 0.845 | 1668.2 |
| LK-007 | lookup | no | — | sí | 0.9568 | 1.000 | 0.739 | 2372.1 |
| LK-009 | lookup | no | — | sí | 0.9636 | 1.000 | 0.892 | 1710.3 |
| LK-010 | lookup | no | — | sí | 0.7338 | 1.000 | 0.770 | 2202.1 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 1597.7 |
| LK-016 | lookup | no | — | sí | 0.9901 | 1.000 | 0.888 | 3121.6 |
| LK-019 | lookup | no | — | sí | 0.9101 | 0.933 | 0.747 | 1816.6 |
| LK-020 | lookup | no | — | sí | 0.9923 | 1.000 | 0.771 | 2443.0 |
| LK-021 | lookup | sí | llm_declined | no | 0.9996 | — | — | 2041.4 |
| LK-023 | lookup | no | — | sí | 0.9967 | 1.000 | 0.695 | 2362.9 |
| LK-024 | lookup | no | — | sí | 0.9918 | 1.000 | 0.723 | 3130.4 |
| LK-025 | lookup | no | — | sí | 0.8739 | 1.000 | 0.841 | 1622.2 |
| LK-026 | lookup | no | — | sí | 0.9800 | 1.000 | 0.795 | 2617.0 |
| LK-029 | lookup | no | — | sí | 0.9992 | 1.000 | 0.652 | 1764.9 |
| LK-030 | lookup | no | — | sí | 0.8633 | 1.000 | 0.793 | 1840.3 |
| LK-032 | lookup | no | — | sí | 0.9999 | 1.000 | 0.859 | 3211.6 |
| LK-034 | lookup | no | — | sí | 0.9571 | 1.000 | 0.444 | 1704.4 |
| LK-035 | lookup | no | — | sí | 0.9946 | 0.500 | 0.699 | 3947.1 |
| LK-036 | lookup | sí | llm_declined | no | 0.9718 | — | — | 1803.1 |
| LK-038 | lookup | no | — | sí | 0.9890 | 1.000 | 0.867 | 1696.5 |
| MN-001 | multi_norma | no | — | sí | 0.9986 | 0.875 | 0.677 | 1771.6 |
| MN-004 | multi_norma | no | — | sí | 0.9860 | 0.983 | 0.525 | 2014.0 |
| MN-005 | multi_norma | no | — | sí | 0.9759 | 1.000 | 0.794 | 2707.3 |
| MN-006 | multi_norma | no | — | sí | 0.9712 | 1.000 | 0.758 | 1796.6 |
| MN-007 | multi_norma | no | — | sí | 0.9999 | 1.000 | 0.579 | 2897.7 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.0875 | — | — | 2275.6 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | 0.880 | 0.621 | 1865.9 |
| MN-014 | multi_norma | no | — | sí | 0.9081 | 0.857 | 0.543 | 1839.8 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | 0.917 | 0.681 | 3318.5 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | 0.958 | 0.668 | 1844.7 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | 1.000 | 0.642 | 2107.2 |
| MN-022 | multi_norma | no | — | sí | 0.9960 | 1.000 | 0.652 | 2847.6 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | 0.750 | 0.764 | 1887.8 |
| MN-024 | multi_norma | sí | llm_declined | no | 0.7765 | — | — | 1686.1 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 1769.3 |
| OOC-002 | out_of_corpus | sí | llm_declined | sí | 0.9231 | — | — | 2928.9 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 1857.2 |
| OOC-006 | out_of_corpus | sí | llm_declined | sí | 0.9106 | — | — | 1821.2 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 2965.6 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0081 | — | — | 2009.4 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 1729.0 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.2687 | — | — | 1859.1 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 1718.0 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 2028.2 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 1727.8 |
