# Stage 2 Baseline Evaluation

[simulated] Chronological split: 60% train / 20% validation / 20% test; seed `42`.
[simulated] Test dates: `2025-02-23` through `2025-03-06`.

| Stops remaining | Current-delay MAE | Schedule-only MAE | Current median AE | Schedule median AE | Current coverage | Schedule coverage |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5.68 | 9.53 | 3.40 | 8.88 | 0.805 | 0.814 |
| 2 | 5.19 | 8.58 | 3.13 | 7.47 | 0.814 | 0.813 |
| 3 | 4.95 | 7.85 | 2.80 | 6.12 | 0.798 | 0.800 |
| 4 | 4.36 | 6.80 | 2.48 | 4.68 | 0.810 | 0.799 |
| 5 | 4.15 | 6.12 | 2.23 | 3.98 | 0.790 | 0.814 |
| 6 | 3.67 | 5.15 | 2.03 | 3.10 | 0.784 | 0.819 |
| 7 | 2.36 | 3.51 | 1.50 | 2.17 | 0.877 | 0.838 |
| 8 | 2.44 | 3.39 | 1.43 | 2.34 | 0.845 | 0.846 |
| 9 | 2.02 | 2.56 | 1.27 | 1.67 | 0.815 | 0.773 |
| 10 | 1.34 | 1.60 | 1.02 | 1.07 | 0.822 | 0.839 |
| 11 | 1.55 | 1.55 | 0.92 | 0.92 | 0.792 | 0.708 |

## Overall Comparison

| Predictor | MAE (min) | Median AE (min) | P10-P90 coverage |
|---|---:|---:|---:|
| Current-delay baseline | 4.26 | 2.30 | 0.811 |
| Schedule-only | 6.69 | 4.02 | 0.812 |

[simulated] The current-delay baseline beats schedule-only by **2.43 MAE minutes**.

## Prediction Sources

[simulated] Total prediction points: **4094**.
[simulated] eta_source=none: **9** (0.002); observed current delay: **3413** (0.834); delay 0 (no stop passed): **672** (0.164).

| Stops remaining | None count/share | Observed-delay count/share | Delay-0 count/share |
|---:|---:|---:|---:|
| 1 | 1/715 (0.001) | 642/715 (0.898) | 72/715 (0.101) |
| 2 | 1/646 (0.002) | 573/646 (0.887) | 72/646 (0.111) |
| 3 | 1/576 (0.002) | 503/576 (0.873) | 72/576 (0.125) |
| 4 | 1/507 (0.002) | 434/507 (0.856) | 72/507 (0.142) |
| 5 | 1/440 (0.002) | 367/440 (0.834) | 72/440 (0.164) |
| 6 | 1/371 (0.003) | 298/371 (0.803) | 72/371 (0.194) |
| 7 | 1/302 (0.003) | 229/302 (0.758) | 72/302 (0.238) |
| 8 | 1/208 (0.005) | 159/208 (0.764) | 48/208 (0.231) |
| 9 | 1/163 (0.006) | 114/163 (0.699) | 48/163 (0.294) |
| 10 | 0/118 (0.000) | 70/118 (0.593) | 48/118 (0.407) |
| 11 | 0/48 (0.000) | 24/48 (0.500) | 24/48 (0.500) |

## Carry-over Diagnostics

[simulated] Correlation(current observed delay, true remaining error): **0.595**.
[simulated] Correlation(delay at consecutive stops): **0.935**.
