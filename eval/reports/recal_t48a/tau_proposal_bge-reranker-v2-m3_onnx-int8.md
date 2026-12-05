# Propuesta de calibración de τ — `BAAI/bge-reranker-v2-m3` (`onnx-int8`)

| Métrica | Valor |
| :--- | :--- |
| Reranker | `BAAI/bge-reranker-v2-m3` (onnx-int8) |
| Señal elegida | `max` |
| `top_k` candidatos | `10` |
| Recall@5 medio por `top_k` | `k=10`: 0.8750 · `k=15`: 0.8750 · `k=20`: 0.8438 |
| `tau_logit` (mediana CV-5) | `-1.980711` |
| `tau` (`sigmoid(tau_logit)`) | `0.121243` |
| `tau_logit` global (cordura) | `-1.980711` (F1 = 0.8889) |
| Varianza / Rango τ (folds) | `0.0284` / `0.4840` |
| `unstable` (> 2.0) | no |
| F1 por fold | 0.0000, 1.0000, 1.0000, 1.0000, 1.0000 |
| τ por fold (logits) | -1.9807, -1.8823, -2.3663, -1.9807, -1.9807 |
| Tasa de saturación (> 0.999) | `0.0%` (answer: 0.0%, abstain: 0.0%) |
| Casos (`in_tau_calibration`) | `21` |
| `dataset_version` | `21b4cb61a621d7f7…` |
| `git_sha` | `unknown` |

## Histograma de logits por clase

| Rango de logit | Contestables (`answer`) | Fuera de corpus (`abstain`) |
| :--- | :---: | :---: |
| [-12.0, -8.0) | 0 | 0 |
| [-8.0, -4.0) | 0 | 1 |
| [-4.0, -2.0) | 0 | 3 |
| [-2.0, 0.0) | 3 | 0 |
| [0.0, 2.0) | 4 | 1 |
| [2.0, 4.0) | 3 | 0 |
| [4.0, 8.0) | 6 | 0 |
| [8.0, 12.0) | 0 | 0 |
