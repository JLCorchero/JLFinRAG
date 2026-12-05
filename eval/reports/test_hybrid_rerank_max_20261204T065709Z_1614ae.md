# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261204T065709Z_1614ae` (FINAL)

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
| Recall@5 | 0.9250 [0.8625, 0.9750] |
| MRR | 0.9625 [0.9247, 1.0000] |
| NDCG@5 | 0.9021 [0.8510, 0.9495] |
| Faithfulness (RAGAS) | 0.9068 [0.8284, 0.9684] |
| Answer Relevancy (RAGAS) | 0.7418 [0.7049, 0.7792] |
| Citation Precision | 0.8467 [0.7657, 0.9210] |
| Citation Recall | 0.8250 [0.7125, 0.9250] |
| Abstention Precision | 0.7619 |
| Abstention Recall | 1.0000 |
| Abstention F1 | 0.8649 [0.7222, 0.9643] |
| Latencia P50 (ms) | 16617.1 [14710.2, 18517.4] |
| Latencia P95 (ms) | 26727.2 [23719.7, 41476.9] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.8342 | 1.000 | 0.680 | 55832.4 |
| ADV-004 | adversarial | no | — | sí | 0.9159 | 1.000 | 0.623 | 12728.5 |
| ADV-005 | adversarial | no | — | sí | 0.9813 | 1.000 | 0.651 | 14906.8 |
| ADV-007 | adversarial | no | — | sí | 0.2820 | 1.000 | 0.518 | 12371.2 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0007 | — | — | 12856.8 |
| ADV-010 | adversarial | sí | llm_declined | sí | 0.2371 | — | — | 10338.4 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.0939 | — | — | 13954.1 |
| ADV-013 | adversarial | sí | llm_declined | sí | 0.2434 | — | — | 15476.3 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0395 | — | — | 19138.5 |
| LK-002 | lookup | no | — | sí | 0.8343 | 1.000 | 0.962 | 16672.5 |
| LK-003 | lookup | no | — | sí | 0.1531 | 0.971 | 0.746 | 14801.7 |
| LK-005 | lookup | no | — | sí | 0.9760 | 1.000 | 0.845 | 36691.7 |
| LK-007 | lookup | no | — | sí | 0.9656 | 1.000 | 0.732 | 18770.1 |
| LK-009 | lookup | no | — | sí | 0.9621 | 1.000 | 0.853 | 21389.6 |
| LK-010 | lookup | no | — | sí | 0.9717 | 1.000 | 0.838 | 10690.3 |
| LK-015 | lookup | no | — | sí | 0.6969 | 0.727 | 0.756 | 13755.5 |
| LK-016 | lookup | no | — | sí | 0.9514 | 1.000 | 0.921 | 17294.9 |
| LK-019 | lookup | no | — | sí | 0.7825 | 0.643 | 0.756 | 22373.0 |
| LK-020 | lookup | no | — | sí | 0.9863 | 1.000 | 0.771 | 25810.6 |
| LK-021 | lookup | sí | llm_declined | no | 0.9919 | — | — | 20940.6 |
| LK-023 | lookup | no | — | sí | 0.9977 | 1.000 | 0.960 | 23363.3 |
| LK-024 | lookup | no | — | sí | 0.9956 | 0.929 | 0.718 | 17814.5 |
| LK-025 | lookup | no | — | sí | 0.9744 | 1.000 | 0.835 | 11084.8 |
| LK-026 | lookup | no | — | sí | 0.9834 | 0.800 | 0.662 | 16997.8 |
| LK-029 | lookup | no | — | sí | 0.9801 | 1.000 | 0.675 | 18517.4 |
| LK-030 | lookup | no | — | sí | 0.9570 | 1.000 | 0.722 | 22201.1 |
| LK-032 | lookup | no | — | sí | 0.9974 | 1.000 | 0.852 | 17022.3 |
| LK-034 | lookup | no | — | sí | 0.7306 | 1.000 | 0.633 | 26794.8 |
| LK-035 | lookup | no | — | sí | 0.9801 | 0.000 | 0.787 | 22801.4 |
| LK-036 | lookup | sí | llm_declined | no | 0.9978 | — | — | 12202.1 |
| LK-038 | lookup | no | — | sí | 0.9829 | 1.000 | 0.854 | 14498.1 |
| MN-001 | multi_norma | no | — | sí | 0.9925 | 0.917 | 0.702 | 18564.5 |
| MN-004 | multi_norma | no | — | sí | 0.9821 | 0.957 | 0.572 | 18221.6 |
| MN-005 | multi_norma | no | — | sí | 0.9930 | 0.976 | 0.809 | 26704.7 |
| MN-006 | multi_norma | no | — | sí | 0.9325 | 0.833 | 0.788 | 25200.2 |
| MN-007 | multi_norma | no | — | sí | 0.9905 | 1.000 | 0.562 | 12213.9 |
| MN-011 | multi_norma | no | — | sí | 0.4423 | 0.188 | 0.624 | 25378.0 |
| MN-012 | multi_norma | no | — | sí | 0.8562 | 1.000 | 0.778 | 13927.4 |
| MN-014 | multi_norma | no | — | sí | 0.9545 | 1.000 | 0.615 | 17469.6 |
| MN-018 | multi_norma | no | — | sí | 0.5721 | 1.000 | 0.783 | 16561.7 |
| MN-019 | multi_norma | sí | llm_declined | no | 0.8120 | — | — | 13921.8 |
| MN-020 | multi_norma | no | — | sí | 0.8418 | 0.800 | 0.718 | 13767.6 |
| MN-022 | multi_norma | no | — | sí | 0.9819 | 1.000 | 0.661 | 13478.5 |
| MN-023 | multi_norma | sí | llm_declined | no | 0.8499 | — | — | 12698.9 |
| MN-024 | multi_norma | sí | llm_declined | no | 0.8649 | — | — | 13928.3 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0406 | — | — | 14697.6 |
| OOC-002 | out_of_corpus | sí | llm_declined | sí | 0.8527 | — | — | 18767.7 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0721 | — | — | 23237.1 |
| OOC-006 | out_of_corpus | sí | llm_declined | sí | 0.8466 | — | — | 14275.5 |
| OOC-007 | out_of_corpus | sí | llm_declined | sí | 0.1903 | — | — | 18848.9 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0052 | — | — | 14723.2 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0746 | — | — | 16070.1 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0998 | — | — | 16419.5 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0692 | — | — | 14229.4 |
| OOC-016 | out_of_corpus | sí | llm_declined | sí | 0.1465 | — | — | 13681.5 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0258 | — | — | 22316.3 |
