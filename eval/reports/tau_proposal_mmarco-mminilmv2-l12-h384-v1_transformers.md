# Propuesta de calibración de τ — `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (`transformers`)

| Métrica | Valor |
| :--- | :--- |
| Reranker | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (transformers) |
| Señal elegida | `max` |
| `top_k` candidatos | `10` |
| Recall@5 medio por `top_k` | `k=10`: 0.8438 · `k=15`: 0.8438 · `k=20`: 0.8438 |
| `tau_logit` (mediana CV-5) | `-0.962105` |
| `tau` (`sigmoid(tau_logit)`) | `0.276457` |
| `tau_logit` global (cordura) | `-0.962105` (F1 = 1.0000) |
| Varianza / Rango τ (folds) | `0.0151` / `0.3851` |
| `unstable` (> 2.0) | no |
| F1 por fold | 1.0000, 0.6667, 1.0000, 0.0000, 1.0000 |
| τ por fold (logits) | -0.9621, -0.7375, -0.9621, -1.1226, -0.9621 |
| Tasa de saturación (> 0.999) | `9.5%` (answer: 12.5%, abstain: 0.0%) |
| Casos (`in_tau_calibration`) | `21` |
| `dataset_version` | `21b4cb61a621d7f7…` |
| `git_sha` | `unknown` |

## Histograma de logits por clase

| Rango de logit | Contestables (`answer`) | Fuera de corpus (`abstain`) |
| :--- | :---: | :---: |
| [-12.0, -8.0) | 0 | 0 |
| [-8.0, -4.0) | 0 | 2 |
| [-4.0, -2.0) | 0 | 1 |
| [-2.0, 0.0) | 3 | 2 |
| [0.0, 2.0) | 6 | 0 |
| [2.0, 4.0) | 0 | 0 |
| [4.0, 8.0) | 5 | 0 |
| [8.0, 12.0) | 2 | 0 |
