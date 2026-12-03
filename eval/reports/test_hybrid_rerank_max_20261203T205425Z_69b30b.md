# Informe de evaluación FinRAG — `test_hybrid_rerank_max_20261203T205425Z_69b30b` (FINAL)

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
| Recall@5 | 0.9125 [0.8500, 0.9625] |
| MRR | 0.9583 [0.9083, 1.0000] |
| NDCG@5 | 0.8943 [0.8404, 0.9466] |
| Abstention Precision | 0.9091 |
| Abstention Recall | 0.6250 |
| Abstention F1 | 0.7407 [0.5000, 0.9091] |
| Latencia P50 (ms) | 16892.7 [16284.2, 17408.8] |
| Latencia P95 (ms) | 20321.8 [19289.9, 28643.8] |

## Resultados por caso

| Case | Categoría | Abstención | Motivo | Correcto | Rerank máx. | Faith. | Relev. | Latencia (ms) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| ADV-003 | adversarial | no | — | sí | 0.9368 | — | — | 51618.4 |
| ADV-004 | adversarial | no | — | sí | 0.9690 | — | — | 20166.6 |
| ADV-005 | adversarial | no | — | sí | 0.9913 | — | — | 19754.3 |
| ADV-007 | adversarial | no | — | sí | 0.3654 | — | — | 15135.5 |
| ADV-008 | adversarial | sí | low_retrieval_score | sí | 0.0004 | — | — | 16866.9 |
| ADV-010 | adversarial | no | — | no | 0.2418 | — | — | 12377.2 |
| ADV-012 | adversarial | sí | low_retrieval_score | sí | 0.1116 | — | — | 14724.1 |
| ADV-013 | adversarial | no | — | no | 0.1953 | — | — | 15895.5 |
| ADV-014 | adversarial | sí | low_retrieval_score | sí | 0.0204 | — | — | 15807.0 |
| LK-002 | lookup | no | — | sí | 0.8212 | — | — | 16398.9 |
| LK-003 | lookup | sí | low_retrieval_score | no | 0.1019 | — | — | 16918.6 |
| LK-005 | lookup | no | — | sí | 0.9825 | — | — | 16123.3 |
| LK-007 | lookup | no | — | sí | 0.9796 | — | — | 17885.1 |
| LK-009 | lookup | no | — | sí | 0.9558 | — | — | 16988.4 |
| LK-010 | lookup | no | — | sí | 0.9766 | — | — | 18712.5 |
| LK-015 | lookup | no | — | sí | 0.7076 | — | — | 16711.4 |
| LK-016 | lookup | no | — | sí | 0.9570 | — | — | 20277.8 |
| LK-019 | lookup | no | — | sí | 0.8294 | — | — | 19135.1 |
| LK-020 | lookup | no | — | sí | 0.9874 | — | — | 16234.1 |
| LK-021 | lookup | no | — | sí | 0.9954 | — | — | 15118.4 |
| LK-023 | lookup | no | — | sí | 0.9986 | — | — | 15768.9 |
| LK-024 | lookup | no | — | sí | 0.9969 | — | — | 15658.7 |
| LK-025 | lookup | no | — | sí | 0.9785 | — | — | 15803.2 |
| LK-026 | lookup | no | — | sí | 0.9901 | — | — | 18504.5 |
| LK-029 | lookup | no | — | sí | 0.9911 | — | — | 17410.9 |
| LK-030 | lookup | no | — | sí | 0.9678 | — | — | 15536.3 |
| LK-032 | lookup | no | — | sí | 0.9986 | — | — | 17541.7 |
| LK-034 | lookup | no | — | sí | 0.6685 | — | — | 14215.0 |
| LK-035 | lookup | no | — | sí | 0.9910 | — | — | 17751.0 |
| LK-036 | lookup | no | — | sí | 0.9988 | — | — | 16334.3 |
| LK-038 | lookup | no | — | sí | 0.9915 | — | — | 16496.0 |
| MN-001 | multi_norma | no | — | sí | 0.9928 | — | — | 19025.1 |
| MN-004 | multi_norma | no | — | sí | 0.9873 | — | — | 17188.7 |
| MN-005 | multi_norma | no | — | sí | 0.9941 | — | — | 17877.7 |
| MN-006 | multi_norma | no | — | sí | 0.9296 | — | — | 16702.9 |
| MN-007 | multi_norma | no | — | sí | 0.9937 | — | — | 15001.7 |
| MN-011 | multi_norma | no | — | sí | 0.5644 | — | — | 19117.7 |
| MN-012 | multi_norma | no | — | sí | 0.8123 | — | — | 16019.7 |
| MN-014 | multi_norma | no | — | sí | 0.9583 | — | — | 17866.7 |
| MN-018 | multi_norma | no | — | sí | 0.5253 | — | — | 15008.2 |
| MN-019 | multi_norma | no | — | sí | 0.8043 | — | — | 19910.2 |
| MN-020 | multi_norma | no | — | sí | 0.8905 | — | — | 16589.5 |
| MN-022 | multi_norma | no | — | sí | 0.9873 | — | — | 14300.2 |
| MN-023 | multi_norma | no | — | sí | 0.8869 | — | — | 14122.2 |
| MN-024 | multi_norma | no | — | sí | 0.9135 | — | — | 17221.4 |
| OOC-001 | out_of_corpus | sí | low_retrieval_score | sí | 0.0273 | — | — | 17406.7 |
| OOC-002 | out_of_corpus | no | — | no | 0.8383 | — | — | 17348.2 |
| OOC-005 | out_of_corpus | sí | low_retrieval_score | sí | 0.0494 | — | — | 15890.3 |
| OOC-006 | out_of_corpus | no | — | no | 0.8133 | — | — | 17327.8 |
| OOC-007 | out_of_corpus | no | — | no | 0.1588 | — | — | 20985.6 |
| OOC-008 | out_of_corpus | sí | low_retrieval_score | sí | 0.0029 | — | — | 15899.1 |
| OOC-010 | out_of_corpus | sí | low_retrieval_score | sí | 0.0478 | — | — | 18187.8 |
| OOC-012 | out_of_corpus | sí | low_retrieval_score | sí | 0.0909 | — | — | 20453.9 |
| OOC-014 | out_of_corpus | sí | low_retrieval_score | sí | 0.0459 | — | — | 14603.4 |
| OOC-016 | out_of_corpus | no | — | no | 0.1333 | — | — | 19002.5 |
| OOC-020 | out_of_corpus | sí | low_retrieval_score | sí | 0.0209 | — | — | 17965.4 |
