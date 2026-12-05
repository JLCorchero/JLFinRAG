# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261202T232316Z_6c1284` (FINAL)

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
| Recall@5 | 0.9125 [0.8500, 0.9625] |
| MRR | 0.9583 [0.9083, 1.0000] |
| NDCG@5 | 0.8943 [0.8404, 0.9466] |
| Abstention Precision | 0.9091 |
| Abstention Recall | 0.6250 |
| Abstention F1 | 0.7407 [0.5000, 0.9091] |
| Latencia P50 (ms) | 16849.9 [16240.3, 17615.2] |
| Latencia P95 (ms) | 20063.7 [18628.7, 25615.3] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.9368 | — | — | 40437.9 |
| ADV-004 | adversarial | no | — | sí | 0.9690 | — | — | 18101.2 |
| ADV-005 | adversarial | no | — | sí | 0.9913 | — | — | 16394.4 |
| ADV-007 | adversarial | no | — | sí | 0.3654 | — | — | 16757.3 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0004 | — | — | 14364.8 |
| ADV-010 | adversarial | no | — | no | 0.2418 | — | — | 13759.5 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.1116 | — | — | 12246.6 |
| ADV-013 | adversarial | no | — | no | 0.1953 | — | — | 20469.9 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0204 | — | — | 18834.5 |
| LK-002 | lookup | no | — | sí | 0.8212 | — | — | 19555.8 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1019 | — | — | 19008.1 |
| LK-005 | lookup | no | — | sí | 0.9825 | — | — | 15426.4 |
| LK-007 | lookup | no | — | sí | 0.9796 | — | — | 16888.9 |
| LK-009 | lookup | no | — | sí | 0.9558 | — | — | 17662.1 |
| LK-010 | lookup | no | — | sí | 0.9766 | — | — | 14907.5 |
| LK-015 | lookup | no | — | sí | 0.7076 | — | — | 16241.2 |
| LK-016 | lookup | no | — | sí | 0.9570 | — | — | 15328.8 |
| LK-019 | lookup | no | — | sí | 0.8294 | — | — | 17768.1 |
| LK-020 | lookup | no | — | sí | 0.9874 | — | — | 17643.7 |
| LK-021 | lookup | no | — | sí | 0.9954 | — | — | 15527.4 |
| LK-023 | lookup | no | — | sí | 0.9986 | — | — | 13910.0 |
| LK-024 | lookup | no | — | sí | 0.9969 | — | — | 16048.0 |
| LK-025 | lookup | no | — | sí | 0.9785 | — | — | 13906.3 |
| LK-026 | lookup | no | — | sí | 0.9901 | — | — | 17321.4 |
| LK-029 | lookup | no | — | sí | 0.9911 | — | — | 15782.5 |
| LK-030 | lookup | no | — | sí | 0.9678 | — | — | 18585.7 |
| LK-032 | lookup | no | — | sí | 0.9986 | — | — | 16012.7 |
| LK-034 | lookup | no | — | sí | 0.6685 | — | — | 15752.8 |
| LK-035 | lookup | no | — | sí | 0.9910 | — | — | 16810.8 |
| LK-036 | lookup | no | — | sí | 0.9988 | — | — | 17174.2 |
| LK-038 | lookup | no | — | sí | 0.9915 | — | — | 16027.1 |
| MN-001 | multi_norma | no | — | sí | 0.9928 | — | — | 18142.2 |
| MN-004 | multi_norma | no | — | sí | 0.9873 | — | — | 17598.0 |
| MN-005 | multi_norma | no | — | sí | 0.9941 | — | — | 15932.0 |
| MN-006 | multi_norma | no | — | sí | 0.9296 | — | — | 17632.4 |
| MN-007 | multi_norma | no | — | sí | 0.9937 | — | — | 17648.5 |
| MN-011 | multi_norma | no | — | sí | 0.5644 | — | — | 19928.3 |
| MN-012 | multi_norma | no | — | sí | 0.8123 | — | — | 16966.9 |
| MN-014 | multi_norma | no | — | sí | 0.9617 | — | — | 16489.0 |
| MN-018 | multi_norma | no | — | sí | 0.5253 | — | — | 16652.9 |
| MN-019 | multi_norma | no | — | sí | 0.8043 | — | — | 17809.2 |
| MN-020 | multi_norma | no | — | sí | 0.8905 | — | — | 17196.9 |
| MN-022 | multi_norma | no | — | sí | 0.9873 | — | — | 15619.1 |
| MN-023 | multi_norma | no | — | sí | 0.8869 | — | — | 14600.8 |
| MN-024 | multi_norma | no | — | sí | 0.9135 | — | — | 16345.8 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0273 | — | — | 18694.9 |
| OOC-002 | out_of_corpus | no | — | no | 0.8383 | — | — | 17411.6 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0494 | — | — | 14137.4 |
| OOC-006 | out_of_corpus | no | — | no | 0.8133 | — | — | 18606.6 |
| OOC-007 | out_of_corpus | no | — | no | 0.1588 | — | — | 18107.7 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0029 | — | — | 15477.2 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0478 | — | — | 18354.8 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0909 | — | — | 20674.4 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0459 | — | — | 16239.4 |
| OOC-016 | out_of_corpus | no | — | no | 0.1333 | — | — | 15106.7 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0209 | — | — | 18302.0 |
