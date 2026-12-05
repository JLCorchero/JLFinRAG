# Propuesta de calibración de τ — `BAAI/bge-reranker-v2-m3` (`transformers`)

| Métrica | Valor |
| :--- | :--- |
| Reranker | `BAAI/bge-reranker-v2-m3` (transformers) |
| Señal elegida | `max` |
| `top_k` candidatos | `10` |
| Recall@5 medio por `top_k` | `k=10`: 0.8750 · `k=15`: 0.8438 · `k=20`: 0.8438 |
| `tau_logit` (mediana CV-5) | `-1.981096` |
| `tau` (`sigmoid(tau_logit)`) | `0.121202` |
| `tau_logit` global (cordura) | `-1.981096` (F1 = 0.8889) |
| Varianza / Rango τ (folds) | `0.0112` / `0.3208` |
| `unstable` (> 2.0) | no |
| F1 por fold | 0.0000, 1.0000, 1.0000, 1.0000, 1.0000 |
| τ por fold (logits) | -1.9811, -1.9811, -1.8810, -1.9811, -2.2018 |
| Tasa de saturación (> 0.999) | `0.0%` (answer: 0.0%, abstain: 0.0%) |
| Casos (`in_tau_calibration`) | `21` |
| `dataset_version` | `21b4cb61a621d7f7…` |
| `git_sha` | `unknown` |

## Histograma de logits por clase

| Rango de logit | Contestables (`answer`) | Fuera de corpus (`abstain`) |
| :--- | :---: | :---: |
| [-12.0, -8.0) | 0 | 0 |
| [-8.0, -4.0) | 0 | 2 |
| [-4.0, -2.0) | 0 | 2 |
| [-2.0, 0.0) | 3 | 0 |
| [0.0, 2.0) | 4 | 1 |
| [2.0, 4.0) | 2 | 0 |
| [4.0, 8.0) | 7 | 0 |
| [8.0, 12.0) | 0 | 0 |
