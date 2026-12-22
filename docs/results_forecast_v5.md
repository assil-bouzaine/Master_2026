# Forecasts 4 and 12 weeks ahead (generated)

`python -m src.analysis.forecast_report`, dataset v5. Rules fixed beforehand: `docs/analysis_plan_v3.md` §9 item 16. Exploratory. All rows share the same well-weeks; 33 core wells, medians. Skill is against anomaly persistence at the same horizon.

## 4 weeks ahead

| Forecast | Drought NSE | Drought skill | Drought RMSE (m) | Recovery NSE | Recovery skill |
|---|--:|--:|--:|--:|--:|
| Anomaly persistence | 0.72 | 0.00 | 0.176 | 0.60 | 0.00 |
| Chronos-2, zero-shot | 0.83 | 0.26 | 0.125 | 0.65 | 0.08 |
| Chronos-2, fine-tuned | 0.82 | 0.30 | 0.129 | 0.64 | 0.03 |
| Hybrid D | 0.68 | -0.21 | 0.221 | 0.43 | -0.19 |
| Hybrid C | 0.64 | -0.33 | 0.262 | 0.57 | -0.11 |
| Hybrid D + Chronos-2 (average) | 0.82 | 0.22 | 0.144 | 0.61 | 0.02 |
| Hybrid D, known forcing (upper bound) | 0.79 | 0.04 | 0.213 | 0.78 | 0.37 |

Per-well log RMSE ratio in the drought (negative: the first is more accurate), median with its cluster-bootstrap interval:

| Contrast | Median | 95 % interval | Wells better |
|---|--:|---|--:|
| Hybrid D vs Anomaly persistence | +0.096 | [+0.024, +0.204] | 24% of 33 |
| Hybrid D vs Chronos-2, fine-tuned | +0.281 | [+0.228, +0.418] | 6% of 33 |
| Hybrid D vs Hybrid C | -0.047 | [-0.128, -0.016] | 70% of 33 |
| Chronos-2, fine-tuned vs Anomaly persistence | -0.175 | [-0.269, -0.128] | 91% of 33 |
| Hybrid D + Chronos-2 (average) vs Chronos-2, fine-tuned | +0.042 | [+0.020, +0.117] | 27% of 33 |
| Hybrid D, known forcing (upper bound) vs Hybrid D | -0.043 | [-0.166, +0.017] | 64% of 33 |

Warnings of a low level (SGI below the 20 % quantile, monthly):

| Forecast | Period | Low months observed | Detected | False alarms | Critical success index | Exact class |
|---|---|--:|--:|--:|--:|--:|
| Anomaly persistence | drought | 63% | 90% | 7% | 0.84 | 72% |
| Anomaly persistence | recovery | 23% | 87% | 21% | 0.71 | 57% |
| Chronos-2, zero-shot | drought | 63% | 91% | 5% | 0.87 | 75% |
| Chronos-2, zero-shot | recovery | 23% | 94% | 24% | 0.72 | 61% |
| Chronos-2, fine-tuned | drought | 63% | 93% | 6% | 0.88 | 77% |
| Chronos-2, fine-tuned | recovery | 23% | 96% | 26% | 0.72 | 62% |
| Hybrid D | drought | 63% | 85% | 6% | 0.80 | 66% |
| Hybrid D | recovery | 23% | 83% | 35% | 0.57 | 53% |
| Hybrid C | drought | 63% | 83% | 7% | 0.78 | 65% |
| Hybrid C | recovery | 23% | 81% | 27% | 0.62 | 51% |
| Hybrid D + Chronos-2 (average) | drought | 63% | 89% | 6% | 0.84 | 72% |
| Hybrid D + Chronos-2 (average) | recovery | 23% | 90% | 28% | 0.67 | 59% |
| Hybrid D, known forcing (upper bound) | drought | 63% | 92% | 7% | 0.86 | 75% |
| Hybrid D, known forcing (upper bound) | recovery | 23% | 82% | 23% | 0.66 | 58% |

## 12 weeks ahead

| Forecast | Drought NSE | Drought skill | Drought RMSE (m) | Recovery NSE | Recovery skill |
|---|--:|--:|--:|--:|--:|
| Anomaly persistence | 0.15 | 0.00 | 0.437 | -0.85 | 0.00 |
| Chronos-2, zero-shot | 0.43 | 0.31 | 0.309 | -0.09 | 0.27 |
| Chronos-2, fine-tuned | 0.44 | 0.35 | 0.293 | -0.10 | 0.26 |
| Hybrid D | 0.14 | 0.02 | 0.409 | -0.30 | 0.29 |
| Hybrid C | -0.07 | -0.04 | 0.419 | -0.11 | 0.27 |
| Hybrid D + Chronos-2 (average) | 0.48 | 0.34 | 0.292 | -0.04 | 0.28 |
| Hybrid D, known forcing (upper bound) | 0.17 | -0.05 | 0.648 | 0.44 | 0.69 |

Per-well log RMSE ratio in the drought (negative: the first is more accurate), median with its cluster-bootstrap interval:

| Contrast | Median | 95 % interval | Wells better |
|---|--:|---|--:|
| Hybrid D vs Anomaly persistence | -0.009 | [-0.098, +0.094] | 55% of 33 |
| Hybrid D vs Chronos-2, fine-tuned | +0.226 | [+0.152, +0.324] | 6% of 33 |
| Hybrid D vs Hybrid C | -0.024 | [-0.102, +0.056] | 58% of 33 |
| Chronos-2, fine-tuned vs Anomaly persistence | -0.212 | [-0.324, -0.114] | 88% of 33 |
| Hybrid D + Chronos-2 (average) vs Chronos-2, fine-tuned | +0.018 | [-0.009, +0.056] | 42% of 33 |
| Hybrid D, known forcing (upper bound) vs Hybrid D | +0.111 | [-0.031, +0.301] | 39% of 33 |

Warnings of a low level (SGI below the 20 % quantile, monthly):

| Forecast | Period | Low months observed | Detected | False alarms | Critical success index | Exact class |
|---|---|--:|--:|--:|--:|--:|
| Anomaly persistence | drought | 63% | 80% | 15% | 0.70 | 56% |
| Anomaly persistence | recovery | 23% | 67% | 47% | 0.42 | 32% |
| Chronos-2, zero-shot | drought | 63% | 81% | 10% | 0.74 | 59% |
| Chronos-2, zero-shot | recovery | 23% | 92% | 45% | 0.52 | 44% |
| Chronos-2, fine-tuned | drought | 63% | 82% | 10% | 0.75 | 61% |
| Chronos-2, fine-tuned | recovery | 23% | 89% | 46% | 0.51 | 42% |
| Hybrid D | drought | 63% | 73% | 14% | 0.65 | 49% |
| Hybrid D | recovery | 23% | 57% | 51% | 0.36 | 31% |
| Hybrid C | drought | 63% | 72% | 15% | 0.63 | 47% |
| Hybrid C | recovery | 23% | 72% | 47% | 0.44 | 34% |
| Hybrid D + Chronos-2 (average) | drought | 63% | 79% | 10% | 0.72 | 57% |
| Hybrid D + Chronos-2 (average) | recovery | 23% | 77% | 45% | 0.47 | 39% |
| Hybrid D, known forcing (upper bound) | drought | 63% | 75% | 22% | 0.62 | 50% |
| Hybrid D, known forcing (upper bound) | recovery | 23% | 27% | 52% | 0.21 | 33% |

## Choices made on validation

| Run | Horizon | Future recharge | rho per week |
|---|--:|---|--:|
| Hybrid D | 4 | bucket | 0.99 |
| Hybrid D | 12 | bucket | 0.97 |
| Hybrid C | 4 | bucket | 0.95 |
| Hybrid C | 12 | bucket | 0.98 |
| Hybrid D, known forcing (upper bound) | 4 | known | 0.97 |
| Hybrid D, known forcing (upper bound) | 12 | known | 0.8 |
