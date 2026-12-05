# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261202T232626Z_62522b` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.2765 (cli)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` |
| Generador / Juez | `—` / `—` |
| Casos / provider_error | `56` / `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.8625 [0.7750, 0.9375] |
| MRR | 0.8375 [0.7375, 0.9209] |
| NDCG@5 | 0.8047 [0.7159, 0.8901] |
| Abstention Precision | 0.6667 |
| Abstention Recall | 0.8750 |
| Abstention F1 | 0.7568 [0.5714, 0.8966] |
| Latencia P50 (ms) | 2254.1 [2147.7, 2410.9] |
| Latencia P95 (ms) | 3867.6 [3301.9, 11122.0] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 32371.2 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 2742.8 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 2992.8 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 2902.9 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 2600.1 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 2153.5 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 1855.1 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 2128.3 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1783.4 |
| LK-002 | lookup | no | — | sí | 0.5258 | — | — | 3278.4 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 1862.6 |
| LK-005 | lookup | no | — | sí | 0.9566 | — | — | 2185.2 |
| LK-007 | lookup | no | — | sí | 0.9568 | — | — | 3590.4 |
| LK-009 | lookup | no | — | sí | 0.9636 | — | — | 2376.5 |
| LK-010 | lookup | no | — | sí | 0.7338 | — | — | 1817.3 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 1768.8 |
| LK-016 | lookup | no | — | sí | 0.9901 | — | — | 2137.8 |
| LK-019 | lookup | no | — | sí | 0.9101 | — | — | 2012.6 |
| LK-020 | lookup | no | — | sí | 0.9923 | — | — | 2605.3 |
| LK-021 | lookup | no | — | sí | 0.9996 | — | — | 3048.5 |
| LK-023 | lookup | no | — | sí | 0.9967 | — | — | 2253.3 |
| LK-024 | lookup | no | — | sí | 0.9918 | — | — | 3566.8 |
| LK-025 | lookup | no | — | sí | 0.8739 | — | — | 2410.9 |
| LK-026 | lookup | no | — | sí | 0.9944 | — | — | 2750.1 |
| LK-029 | lookup | no | — | sí | 0.9981 | — | — | 3838.6 |
| LK-030 | lookup | no | — | sí | 0.8633 | — | — | 2362.0 |
| LK-032 | lookup | no | — | sí | 0.9989 | — | — | 1994.6 |
| LK-034 | lookup | no | — | sí | 0.9679 | — | — | 1728.4 |
| LK-035 | lookup | no | — | sí | 0.9946 | — | — | 2310.0 |
| LK-036 | lookup | no | — | sí | 0.9718 | — | — | 2746.6 |
| LK-038 | lookup | no | — | sí | 0.9890 | — | — | 2040.8 |
| MN-001 | multi_norma | no | — | sí | 0.9999 | — | — | 1874.8 |
| MN-004 | multi_norma | no | — | sí | 0.9846 | — | — | 2103.0 |
| MN-005 | multi_norma | no | — | sí | 0.8922 | — | — | 2381.3 |
| MN-006 | multi_norma | no | — | sí | 0.9502 | — | — | 3123.7 |
| MN-007 | multi_norma | no | — | sí | 0.9998 | — | — | 1967.2 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.1149 | — | — | 3373.4 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | — | — | 2037.8 |
| MN-014 | multi_norma | no | — | sí | 0.9882 | — | — | 2075.6 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | — | — | 2082.5 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | — | — | 2226.4 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | — | — | 1998.7 |
| MN-022 | multi_norma | no | — | sí | 0.9996 | — | — | 2416.3 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | — | — | 4038.9 |
| MN-024 | multi_norma | no | — | sí | 0.7765 | — | — | 2389.9 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 3954.5 |
| OOC-002 | out_of_corpus | no | — | no | 0.9231 | — | — | 2142.0 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 2177.3 |
| OOC-006 | out_of_corpus | no | — | no | 0.9106 | — | — | 3476.6 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 2254.9 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0103 | — | — | 1951.1 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 2155.0 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.1292 | — | — | 2249.8 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 1997.0 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 3202.9 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 2871.6 |
