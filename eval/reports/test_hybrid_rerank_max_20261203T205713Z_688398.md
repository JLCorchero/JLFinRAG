# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T205713Z_688398` (FINAL)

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
| Recall@5 | 0.8625 [0.7750, 0.9375] |
| MRR | 0.8375 [0.7375, 0.9209] |
| NDCG@5 | 0.8047 [0.7159, 0.8901] |
| Abstention Precision | 0.6667 |
| Abstention Recall | 0.8750 |
| Abstention F1 | 0.7568 [0.5714, 0.8966] |
| Latencia P50 (ms) | 2267.4 [1977.0, 2540.8] |
| Latencia P95 (ms) | 4641.6 [3534.0, 8617.0] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | sí | low_retrieval_score | no | 0.0074 | — | — | 17455.5 |
| ADV-004 | adversarial | sí | low_retrieval_score | no | 0.1168 | — | — | 3610.7 |
| ADV-005 | adversarial | sí | low_retrieval_score | no | 0.0072 | — | — | 3396.9 |
| ADV-007 | adversarial | sí | low_retrieval_score | no | 0.1492 | — | — | 2532.3 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0972 | — | — | 1956.1 |
| ADV-010 | adversarial | sí | low_retrieval_score | sí | 0.0533 | — | — | 1532.2 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0188 | — | — | 1418.0 |
| ADV-013 | adversarial | sí | low_retrieval_score | sí | 0.1220 | — | — | 1883.9 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0923 | — | — | 1575.2 |
| LK-002 | lookup | no | — | sí | 0.5258 | — | — | 2402.1 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1069 | — | — | 2833.0 |
| LK-005 | lookup | no | — | sí | 0.9566 | — | — | 1769.0 |
| LK-007 | lookup | no | — | sí | 0.9568 | — | — | 1883.4 |
| LK-009 | lookup | no | — | sí | 0.9636 | — | — | 3058.2 |
| LK-010 | lookup | no | — | sí | 0.7338 | — | — | 2092.8 |
| LK-015 | lookup | sí | low_retrieval_score | no | 0.0496 | — | — | 3794.9 |
| LK-016 | lookup | no | — | sí | 0.9901 | — | — | 2981.6 |
| LK-019 | lookup | no | — | sí | 0.9101 | — | — | 2284.2 |
| LK-020 | lookup | no | — | sí | 0.9923 | — | — | 2876.7 |
| LK-021 | lookup | no | — | sí | 0.9996 | — | — | 1683.5 |
| LK-023 | lookup | no | — | sí | 0.9967 | — | — | 1864.6 |
| LK-024 | lookup | no | — | sí | 0.9918 | — | — | 1771.2 |
| LK-025 | lookup | no | — | sí | 0.8739 | — | — | 1701.1 |
| LK-026 | lookup | no | — | sí | 0.9944 | — | — | 2516.8 |
| LK-029 | lookup | no | — | sí | 0.9981 | — | — | 1943.5 |
| LK-030 | lookup | no | — | sí | 0.8633 | — | — | 1895.0 |
| LK-032 | lookup | no | — | sí | 0.9989 | — | — | 3534.0 |
| LK-034 | lookup | no | — | sí | 0.9679 | — | — | 3069.6 |
| LK-035 | lookup | no | — | sí | 0.9946 | — | — | 3270.8 |
| LK-036 | lookup | no | — | sí | 0.9718 | — | — | 2250.6 |
| LK-038 | lookup | no | — | sí | 0.9890 | — | — | 1808.4 |
| MN-001 | multi_norma | no | — | sí | 0.9999 | — | — | 1939.2 |
| MN-004 | multi_norma | no | — | sí | 0.9846 | — | — | 1859.6 |
| MN-005 | multi_norma | no | — | sí | 0.8922 | — | — | 1997.9 |
| MN-006 | multi_norma | no | — | sí | 0.9502 | — | — | 2158.2 |
| MN-007 | multi_norma | no | — | sí | 0.9998 | — | — | 2038.6 |
| MN-011 | multi_norma | sí | low_retrieval_score | no | 0.1149 | — | — | 3152.4 |
| MN-012 | multi_norma | no | — | sí | 0.9740 | — | — | 2362.8 |
| MN-014 | multi_norma | no | — | sí | 0.9882 | — | — | 3250.9 |
| MN-018 | multi_norma | no | — | sí | 0.5956 | — | — | 2935.4 |
| MN-019 | multi_norma | no | — | sí | 0.4574 | — | — | 3997.9 |
| MN-020 | multi_norma | no | — | sí | 0.8974 | — | — | 2390.1 |
| MN-022 | multi_norma | no | — | sí | 0.9996 | — | — | 2401.0 |
| MN-023 | multi_norma | no | — | sí | 0.9171 | — | — | 2024.7 |
| MN-024 | multi_norma | no | — | sí | 0.7765 | — | — | 1871.9 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0217 | — | — | 1793.0 |
| OOC-002 | out_of_corpus | no | — | no | 0.9231 | — | — | 5636.5 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0257 | — | — | 1776.7 |
| OOC-006 | out_of_corpus | no | — | no | 0.9106 | — | — | 1897.3 |
| OOC-007 | out_of_corpus | sí | low_retrieval_score | sí | 0.2000 | — | — | 5670.8 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0103 | — | — | 4310.0 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0695 | — | — | 2786.2 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.1292 | — | — | 2642.2 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0936 | — | — | 2101.4 |
| OOC-016 | out_of_corpus | sí | low_retrieval_score | sí | 0.0179 | — | — | 1871.8 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0082 | — | — | 2549.2 |
