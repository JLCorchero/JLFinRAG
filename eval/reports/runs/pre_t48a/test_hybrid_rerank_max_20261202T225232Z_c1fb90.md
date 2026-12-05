# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261202T225232Z_c1fb90` (FINAL)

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
| Recall@5 | 0.8750 [0.8000, 0.9378] |
| MRR | 0.8333 [0.7375, 0.9167] |
| NDCG@5 | 0.8033 [0.7208, 0.8816] |
| Abstention Precision | 0.6667 |
| Abstention Recall | 0.8750 |
| Abstention F1 | 0.7568 [0.5714, 0.8966] |
| Latencia P50 (ms) | 2392.2 [2167.5, 2696.0] |
| Latencia P95 (ms) | 4512.4 [3476.7, 8755.4] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 18941.6 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 2204.3 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 2696.0 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 3293.4 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 1813.8 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 1839.9 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 2110.8 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 2429.4 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1716.0 |
| LK-002 | lookup | no | — | sí | 0.5258 | — | — | 1909.4 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 3089.1 |
| LK-005 | lookup | no | — | sí | 0.9566 | — | — | 1875.5 |
| LK-007 | lookup | no | — | sí | 0.9568 | — | — | 2061.2 |
| LK-009 | lookup | no | — | sí | 0.9636 | — | — | 3364.9 |
| LK-010 | lookup | no | — | sí | 0.7338 | — | — | 1783.8 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 1931.7 |
| LK-016 | lookup | no | — | sí | 0.9901 | — | — | 2112.6 |
| LK-019 | lookup | no | — | sí | 0.9101 | — | — | 1912.4 |
| LK-020 | lookup | no | — | sí | 0.9923 | — | — | 2020.1 |
| LK-021 | lookup | no | — | sí | 0.9996 | — | — | 1907.3 |
| LK-023 | lookup | no | — | sí | 0.9967 | — | — | 2292.6 |
| LK-024 | lookup | no | — | sí | 0.9918 | — | — | 1887.8 |
| LK-025 | lookup | no | — | sí | 0.8739 | — | — | 1912.8 |
| LK-026 | lookup | no | — | sí | 0.9800 | — | — | 2154.8 |
| LK-029 | lookup | no | — | sí | 0.9992 | — | — | 3582.3 |
| LK-030 | lookup | no | — | sí | 0.8633 | — | — | 3378.3 |
| LK-032 | lookup | no | — | sí | 0.9999 | — | — | 4609.0 |
| LK-034 | lookup | no | — | sí | 0.9571 | — | — | 3208.6 |
| LK-035 | lookup | no | — | sí | 0.9946 | — | — | 3313.7 |
| LK-036 | lookup | no | — | sí | 0.9718 | — | — | 2390.9 |
| LK-038 | lookup | no | — | sí | 0.9890 | — | — | 2687.5 |
| MN-001 | multi_norma | no | — | sí | 0.9986 | — | — | 2331.8 |
| MN-004 | multi_norma | no | — | sí | 0.9860 | — | — | 2173.1 |
| MN-005 | multi_norma | no | — | sí | 0.9759 | — | — | 2155.4 |
| MN-006 | multi_norma | no | — | sí | 0.9712 | — | — | 3220.8 |
| MN-007 | multi_norma | no | — | sí | 0.9999 | — | — | 1809.3 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.0875 | — | — | 2393.4 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | — | — | 3476.7 |
| MN-014 | multi_norma | no | — | sí | 0.9882 | — | — | 2342.9 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | — | — | 2161.9 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | — | — | 2119.5 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | — | — | 2074.3 |
| MN-022 | multi_norma | no | — | sí | 0.9960 | — | — | 2292.7 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | — | — | 2509.5 |
| MN-024 | multi_norma | no | — | sí | 0.7765 | — | — | 2736.7 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 5360.0 |
| OOC-002 | out_of_corpus | no | — | no | 0.9231 | — | — | 2857.2 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 4480.3 |
| OOC-006 | out_of_corpus | no | — | no | 0.9106 | — | — | 2515.3 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 2777.9 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0081 | — | — | 3081.9 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 3764.9 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.2687 | — | — | 2839.6 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 2443.9 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 2472.0 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 4035.2 |
