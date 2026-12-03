# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T201930Z_581940` (FINAL)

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
| Latencia P50 (ms) | 2003.9 [1951.9, 2096.2] |
| Latencia P95 (ms) | 3379.2 [2908.7, 6686.8] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 13927.0 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 2140.2 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 2181.8 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 1916.2 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 1790.2 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 1701.8 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 1620.5 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 1885.9 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1676.3 |
| LK-002 | lookup | no | — | sí | 0.5258 | — | — | 1978.0 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 2248.5 |
| LK-005 | lookup | no | — | sí | 0.9566 | — | — | 2693.6 |
| LK-007 | lookup | no | — | sí | 0.9568 | — | — | 3209.2 |
| LK-009 | lookup | no | — | sí | 0.9636 | — | — | 2913.7 |
| LK-010 | lookup | no | — | sí | 0.7338 | — | — | 2009.3 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 1666.4 |
| LK-016 | lookup | no | — | sí | 0.9901 | — | — | 1993.0 |
| LK-019 | lookup | no | — | sí | 0.9101 | — | — | 1890.8 |
| LK-020 | lookup | no | — | sí | 0.9923 | — | — | 1998.6 |
| LK-021 | lookup | no | — | sí | 0.9996 | — | — | 1955.2 |
| LK-023 | lookup | no | — | sí | 0.9967 | — | — | 2073.6 |
| LK-024 | lookup | no | — | sí | 0.9918 | — | — | 1897.2 |
| LK-025 | lookup | no | — | sí | 0.8739 | — | — | 1797.0 |
| LK-026 | lookup | no | — | sí | 0.9800 | — | — | 2220.1 |
| LK-029 | lookup | no | — | sí | 0.9992 | — | — | 2036.8 |
| LK-030 | lookup | no | — | sí | 0.8633 | — | — | 1905.2 |
| LK-032 | lookup | no | — | sí | 0.9999 | — | — | 3448.7 |
| LK-034 | lookup | no | — | sí | 0.9571 | — | — | 2326.9 |
| LK-035 | lookup | no | — | sí | 0.9946 | — | — | 2808.6 |
| LK-036 | lookup | no | — | sí | 0.9718 | — | — | 1874.1 |
| LK-038 | lookup | no | — | sí | 0.9890 | — | — | 1944.6 |
| MN-001 | multi_norma | no | — | sí | 0.9986 | — | — | 2053.2 |
| MN-004 | multi_norma | no | — | sí | 0.9860 | — | — | 1912.9 |
| MN-005 | multi_norma | no | — | sí | 0.9759 | — | — | 1922.7 |
| MN-006 | multi_norma | no | — | sí | 0.9712 | — | — | 2020.0 |
| MN-007 | multi_norma | no | — | sí | 0.9999 | — | — | 1885.0 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.0875 | — | — | 2120.4 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | — | — | 1900.4 |
| MN-014 | multi_norma | no | — | sí | 0.9081 | — | — | 2217.3 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | — | — | 2691.9 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | — | — | 4273.4 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | — | — | 3244.7 |
| MN-022 | multi_norma | no | — | sí | 0.9960 | — | — | 1859.5 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | — | — | 1967.2 |
| MN-024 | multi_norma | no | — | sí | 0.7765 | — | — | 1906.3 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 2038.8 |
| OOC-002 | out_of_corpus | no | — | no | 0.9231 | — | — | 1994.4 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 1843.5 |
| OOC-006 | out_of_corpus | no | — | no | 0.9106 | — | — | 2142.5 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 2118.8 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0081 | — | — | 2116.2 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 1954.2 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.2687 | — | — | 2049.0 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 3356.0 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 3339.9 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 1951.9 |
