# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T201706Z_46c1f5` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.2765 (eval/config/tau.json)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` |
| Generador / Juez | `—` / `—` |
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
| Abstention Precision | 0.6667 |
| Abstention Recall | 0.8750 |
| Abstention F1 | 0.7568 [0.5714, 0.8966] |
| Latencia P50 (ms) | 2030.0 [1942.5, 2180.6] |
| Latencia P95 (ms) | 3374.8 [2771.4, 6383.3] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 15327.1 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 1983.6 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 2169.4 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 1904.8 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 1756.8 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 1686.6 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 1919.2 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 1911.8 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1817.0 |
| LK-002 | lookup | no | — | sí | 0.5258 | — | — | 1809.0 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 3247.3 |
| LK-005 | lookup | no | — | sí | 0.9566 | — | — | 2749.4 |
| LK-007 | lookup | no | — | sí | 0.9568 | — | — | 2526.1 |
| LK-009 | lookup | no | — | sí | 0.9636 | — | — | 1949.0 |
| LK-010 | lookup | no | — | sí | 0.7338 | — | — | 1848.0 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 1682.3 |
| LK-016 | lookup | no | — | sí | 0.9901 | — | — | 2081.5 |
| LK-019 | lookup | no | — | sí | 0.9101 | — | — | 2398.8 |
| LK-020 | lookup | no | — | sí | 0.9923 | — | — | 2386.6 |
| LK-021 | lookup | no | — | sí | 0.9996 | — | — | 2489.6 |
| LK-023 | lookup | no | — | sí | 0.9967 | — | — | 1970.2 |
| LK-024 | lookup | no | — | sí | 0.9918 | — | — | 1933.4 |
| LK-025 | lookup | no | — | sí | 0.8739 | — | — | 1821.5 |
| LK-026 | lookup | no | — | sí | 0.9800 | — | — | 2957.1 |
| LK-029 | lookup | no | — | sí | 0.9992 | — | — | 2490.1 |
| LK-030 | lookup | no | — | sí | 0.8633 | — | — | 3377.0 |
| LK-032 | lookup | no | — | sí | 0.9999 | — | — | 1976.7 |
| LK-034 | lookup | no | — | sí | 0.9571 | — | — | 1889.2 |
| LK-035 | lookup | no | — | sí | 0.9946 | — | — | 1882.0 |
| LK-036 | lookup | no | — | sí | 0.9718 | — | — | 1869.3 |
| LK-038 | lookup | no | — | sí | 0.9890 | — | — | 2076.4 |
| MN-001 | multi_norma | no | — | sí | 0.9986 | — | — | 2191.9 |
| MN-004 | multi_norma | no | — | sí | 0.9860 | — | — | 1901.7 |
| MN-005 | multi_norma | no | — | sí | 0.9759 | — | — | 1982.1 |
| MN-006 | multi_norma | no | — | sí | 0.9712 | — | — | 2096.1 |
| MN-007 | multi_norma | no | — | sí | 0.9999 | — | — | 1808.0 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.0875 | — | — | 2140.2 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | — | — | 3402.0 |
| MN-014 | multi_norma | no | — | sí | 0.9081 | — | — | 2753.7 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | — | — | 2758.5 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | — | — | 1980.9 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | — | — | 1968.9 |
| MN-022 | multi_norma | no | — | sí | 0.9960 | — | — | 1781.6 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | — | — | 1889.8 |
| MN-024 | multi_norma | no | — | sí | 0.7765 | — | — | 1928.1 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 2182.1 |
| OOC-002 | out_of_corpus | no | — | no | 0.9231 | — | — | 2569.8 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 2763.3 |
| OOC-006 | out_of_corpus | no | — | no | 0.9106 | — | — | 2228.6 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 2112.6 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0081 | — | — | 3342.6 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 3374.1 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.2687 | — | — | 2241.1 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 2131.2 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 1907.0 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 1936.0 |
