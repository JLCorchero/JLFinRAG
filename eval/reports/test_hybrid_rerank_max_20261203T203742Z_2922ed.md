# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T203742Z_2922ed` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.1212 (eval/config/tau.json)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3` |
| Generador / Juez | `—` / `—` |
| Casos / provider_error | `56` / `0` |
| deterministic_generation_failures | `—` |
| ragas_skipped | `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.9250 [0.8625, 0.9750] |
| MRR | 0.9625 [0.9247, 1.0000] |
| NDCG@5 | 0.9021 [0.8510, 0.9495] |
| Abstention Precision | 1.0000 |
| Abstention Recall | 0.6250 |
| Abstention F1 | 0.7692 [0.5455, 0.9333] |
| Latencia P50 (ms) | 18350.6 [17270.9, 19984.1] |
| Latencia P95 (ms) | 28337.0 [25333.0, 37068.5] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.8342 | — | — | 34372.3 |
| ADV-004 | adversarial | no | — | sí | 0.9159 | — | — | 14175.6 |
| ADV-005 | adversarial | no | — | sí | 0.9813 | — | — | 13919.4 |
| ADV-007 | adversarial | no | — | sí | 0.2820 | — | — | 13974.3 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0007 | — | — | 13547.7 |
| ADV-010 | adversarial | no | — | no | 0.2371 | — | — | 9808.1 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0939 | — | — | 10096.9 |
| ADV-013 | adversarial | no | — | no | 0.2434 | — | — | 12236.6 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0395 | — | — | 10354.0 |
| LK-002 | lookup | no | — | sí | 0.8343 | — | — | 15890.1 |
| LK-003 | lookup | no | — | sí | 0.1531 | — | — | 11233.8 |
| LK-005 | lookup | no | — | sí | 0.9760 | — | — | 12888.5 |
| LK-007 | lookup | no | — | sí | 0.9656 | — | — | 20818.0 |
| LK-009 | lookup | no | — | sí | 0.9621 | — | — | 45157.1 |
| LK-010 | lookup | no | — | sí | 0.9717 | — | — | 23034.7 |
| LK-015 | lookup | no | — | sí | 0.6969 | — | — | 17685.9 |
| LK-016 | lookup | no | — | sí | 0.9514 | — | — | 22833.2 |
| LK-019 | lookup | no | — | sí | 0.7825 | — | — | 27779.4 |
| LK-020 | lookup | no | — | sí | 0.9863 | — | — | 20427.8 |
| LK-021 | lookup | no | — | sí | 0.9919 | — | — | 17344.1 |
| LK-023 | lookup | no | — | sí | 0.9977 | — | — | 19168.0 |
| LK-024 | lookup | no | — | sí | 0.9956 | — | — | 18995.7 |
| LK-025 | lookup | no | — | sí | 0.9744 | — | — | 23049.7 |
| LK-026 | lookup | no | — | sí | 0.9834 | — | — | 21706.7 |
| LK-029 | lookup | no | — | sí | 0.9801 | — | — | 18150.3 |
| LK-030 | lookup | no | — | sí | 0.9570 | — | — | 17197.7 |
| LK-032 | lookup | no | — | sí | 0.9974 | — | — | 18550.9 |
| LK-034 | lookup | no | — | sí | 0.7306 | — | — | 22135.5 |
| LK-035 | lookup | no | — | sí | 0.9801 | — | — | 25793.8 |
| LK-036 | lookup | no | — | sí | 0.9978 | — | — | 19573.0 |
| LK-038 | lookup | no | — | sí | 0.9829 | — | — | 15009.7 |
| MN-001 | multi_norma | no | — | sí | 0.9925 | — | — | 16209.2 |
| MN-004 | multi_norma | no | — | sí | 0.9821 | — | — | 20671.4 |
| MN-005 | multi_norma | no | — | sí | 0.9930 | — | — | 20121.0 |
| MN-006 | multi_norma | no | — | sí | 0.9325 | — | — | 21685.0 |
| MN-007 | multi_norma | no | — | sí | 0.9905 | — | — | 16525.9 |
| MN-011 | multi_norma | no | — | sí | 0.4423 | — | — | 19276.4 |
| MN-012 | multi_norma | no | — | sí | 0.8562 | — | — | 19846.4 |
| MN-014 | multi_norma | no | — | sí | 0.9545 | — | — | 25940.7 |
| MN-018 | multi_norma | no | — | sí | 0.5721 | — | — | 24821.6 |
| MN-019 | multi_norma | no | — | sí | 0.8120 | — | — | 19106.0 |
| MN-020 | multi_norma | no | — | sí | 0.8418 | — | — | 17167.9 |
| MN-022 | multi_norma | no | — | sí | 0.9819 | — | — | 15172.8 |
| MN-023 | multi_norma | no | — | sí | 0.8499 | — | — | 15593.3 |
| MN-024 | multi_norma | no | — | sí | 0.8649 | — | — | 12846.7 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0406 | — | — | 20464.4 |
| OOC-002 | out_of_corpus | no | — | no | 0.8527 | — | — | 22151.9 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0721 | — | — | 17931.5 |
| OOC-006 | out_of_corpus | no | — | no | 0.8466 | — | — | 17743.8 |
| OOC-007 | out_of_corpus | no | — | no | 0.1903 | — | — | 16557.4 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0052 | — | — | 16641.3 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0746 | — | — | 17548.4 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0998 | — | — | 28220.1 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0692 | — | — | 17442.5 |
| OOC-016 | out_of_corpus | no | — | no | 0.1465 | — | — | 28687.6 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0258 | — | — | 26867.3 |
