# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261202T230651Z_a65bf0` (FINAL)

| Campo | Valor |
| :--- | :--- |
| Estado | **FINAL** (—) |
| Split / Modo | `test` / `hybrid_rerank` |
| Señal gate / tau | `max` / `0.1212 (cli)` |
| Embeddings / Reranker | `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3` |
| Generador / Juez | `—` / `—` |
| Casos / provider_error | `56` / `0` |
| dataset_version | `21b4cb61a621d7f78b9fcc646d0e2ac03b778b82a8d76e90993570327bb859e54ef56fb0c438` |
| git_sha | `—` |

## Métricas agregadas (con IC95 bootstrap)

| Métrica | Valor [IC95] |
| :--- | :---: |
| Recall@5 | 0.9250 [0.8625, 0.9750] |
| MRR | 0.9750 [0.9375, 1.0000] |
| NDCG@5 | 0.9107 [0.8625, 0.9545] |
| Abstention Precision | 1.0000 |
| Abstention Recall | 0.6250 |
| Abstention F1 | 0.7692 [0.5455, 0.9333] |
| Latencia P50 (ms) | 13431.8 [13100.5, 14186.4] |
| Latencia P95 (ms) | 17096.7 [15822.2, 36121.6] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.8342 | — | — | 80360.1 |
| ADV-004 | adversarial | no | — | sí | 0.9390 | — | — | 15151.0 |
| ADV-005 | adversarial | no | — | sí | 0.9813 | — | — | 15658.2 |
| ADV-007 | adversarial | no | — | sí | 0.2820 | — | — | 15502.0 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0007 | — | — | 14838.1 |
| ADV-010 | adversarial | no | — | no | 0.2371 | — | — | 10356.6 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0939 | — | — | 10345.8 |
| ADV-013 | adversarial | no | — | no | 0.2434 | — | — | 13238.6 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0395 | — | — | 21375.4 |
| LK-002 | lookup | no | — | sí | 0.8438 | — | — | 18516.3 |
| LK-003 | lookup | no | — | sí | 0.1531 | — | — | 15489.4 |
| LK-005 | lookup | no | — | sí | 0.9760 | — | — | 14747.2 |
| LK-007 | lookup | no | — | sí | 0.9656 | — | — | 13961.4 |
| LK-009 | lookup | no | — | sí | 0.9621 | — | — | 15858.6 |
| LK-010 | lookup | no | — | sí | 0.9717 | — | — | 15657.4 |
| LK-015 | lookup | no | — | sí | 0.6907 | — | — | 12785.0 |
| LK-016 | lookup | no | — | sí | 0.9514 | — | — | 13316.3 |
| LK-019 | lookup | no | — | sí | 0.7825 | — | — | 12700.6 |
| LK-020 | lookup | no | — | sí | 0.9863 | — | — | 13238.6 |
| LK-021 | lookup | no | — | sí | 0.9919 | — | — | 12942.0 |
| LK-023 | lookup | no | — | sí | 0.9977 | — | — | 11568.5 |
| LK-024 | lookup | no | — | sí | 0.9956 | — | — | 13226.1 |
| LK-025 | lookup | no | — | sí | 0.9744 | — | — | 11028.4 |
| LK-026 | lookup | no | — | sí | 0.9851 | — | — | 14687.7 |
| LK-029 | lookup | no | — | sí | 0.9801 | — | — | 16519.3 |
| LK-030 | lookup | no | — | sí | 0.9570 | — | — | 14234.7 |
| LK-032 | lookup | no | — | sí | 0.9974 | — | — | 12716.4 |
| LK-034 | lookup | no | — | sí | 0.7306 | — | — | 12962.7 |
| LK-035 | lookup | no | — | sí | 0.9801 | — | — | 13194.8 |
| LK-036 | lookup | no | — | sí | 0.9978 | — | — | 12343.1 |
| LK-038 | lookup | no | — | sí | 0.9785 | — | — | 14187.1 |
| MN-001 | multi_norma | no | — | sí | 0.9925 | — | — | 13388.6 |
| MN-004 | multi_norma | no | — | sí | 0.9821 | — | — | 15094.7 |
| MN-005 | multi_norma | no | — | sí | 0.9930 | — | — | 12620.2 |
| MN-006 | multi_norma | no | — | sí | 0.9325 | — | — | 14172.7 |
| MN-007 | multi_norma | no | — | sí | 0.9905 | — | — | 10658.6 |
| MN-011 | multi_norma | no | — | sí | 0.4423 | — | — | 16623.5 |
| MN-012 | multi_norma | no | — | sí | 0.8630 | — | — | 12871.1 |
| MN-014 | multi_norma | no | — | sí | 0.9545 | — | — | 13967.6 |
| MN-018 | multi_norma | no | — | sí | 0.5721 | — | — | 12752.8 |
| MN-019 | multi_norma | no | — | sí | 0.7994 | — | — | 13302.9 |
| MN-020 | multi_norma | no | — | sí | 0.8418 | — | — | 14099.7 |
| MN-022 | multi_norma | no | — | sí | 0.9819 | — | — | 10589.7 |
| MN-023 | multi_norma | no | — | sí | 0.8499 | — | — | 12578.4 |
| MN-024 | multi_norma | no | — | sí | 0.8649 | — | — | 14608.5 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0406 | — | — | 14618.4 |
| OOC-002 | out_of_corpus | no | — | no | 0.8527 | — | — | 13474.9 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0721 | — | — | 11170.8 |
| OOC-006 | out_of_corpus | no | — | no | 0.8466 | — | — | 15822.2 |
| OOC-007 | out_of_corpus | no | — | no | 0.1903 | — | — | 14065.7 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0052 | — | — | 13037.1 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0543 | — | — | 12557.7 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0998 | — | — | 15964.5 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0692 | — | — | 12555.8 |
| OOC-016 | out_of_corpus | no | — | no | 0.1465 | — | — | 14185.7 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0258 | — | — | 12956.1 |
