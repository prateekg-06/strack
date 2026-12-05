# Stage 2 Model Evaluation

[simulated] Chronological day split: 60% train / 20% validation / 20% test; seed `42`.
[simulated] Test dates: `2025-02-23` through `2025-03-06`.
[simulated] Training days: **36**; validation days: **12**; test days: **12**.
[simulated] Validation model MAE: **1.39 min** on 3328 fresh cases; current-delay baseline MAE: **3.66 min**.
[simulated] Selected parameters (validation only): `{'n_estimators': 160, 'learning_rate': 0.05, 'num_leaves': 15, 'min_child_samples': 20}`.
[simulated] `stage2.use_model=true`: validation model MAE beats the current-delay baseline.

## [simulated] One-time Test Results

MAE and median absolute error are minutes; coverage is the fraction of actual arrivals within p10-p90.

| Predictor | MAE | Median AE | P10-P90 coverage | N |
|---|---:|---:|---:|---:|
| [simulated] Model (fresh predictions) | 1.83 | 0.60 | 0.725 | 3388 |
| [simulated] Current-delay baseline | 4.05 | 2.17 | 0.832 | 3388 |
| [simulated] Schedule-only reference | 6.94 | 4.33 | 0.813 | 3397 |

## [simulated] Test Results by Stops Remaining

| Stops remaining | Predictor | MAE (min) | Median AE (min) | P10-P90 coverage | N |
|---:|---|---:|---:|---:|---:|
| 1 | [simulated] Model | 2.21 | 0.70 | 0.750 | 637 |
| 1 | [simulated] Current-delay baseline | 5.29 | 3.07 | 0.829 | 637 |
| 1 | [simulated] Schedule-only reference | 9.57 | 8.88 | 0.812 | 638 |
| 2 | [simulated] Model | 1.93 | 0.67 | 0.734 | 568 |
| 2 | [simulated] Current-delay baseline | 4.81 | 2.89 | 0.838 | 568 |
| 2 | [simulated] Schedule-only reference | 8.62 | 7.47 | 0.810 | 569 |
| 3 | [simulated] Model | 2.02 | 0.69 | 0.727 | 499 |
| 3 | [simulated] Current-delay baseline | 4.60 | 2.53 | 0.818 | 499 |
| 3 | [simulated] Schedule-only reference | 7.91 | 6.25 | 0.798 | 500 |
| 4 | [simulated] Model | 1.93 | 0.74 | 0.680 | 431 |
| 4 | [simulated] Current-delay baseline | 4.03 | 2.32 | 0.831 | 431 |
| 4 | [simulated] Schedule-only reference | 6.87 | 4.85 | 0.794 | 432 |
| 5 | [simulated] Model | 2.03 | 0.62 | 0.698 | 364 |
| 5 | [simulated] Current-delay baseline | 3.88 | 1.99 | 0.810 | 364 |
| 5 | [simulated] Schedule-only reference | 6.22 | 3.98 | 0.827 | 365 |
| 6 | [simulated] Model | 1.89 | 0.59 | 0.699 | 296 |
| 6 | [simulated] Current-delay baseline | 3.44 | 1.95 | 0.807 | 296 |
| 6 | [simulated] Schedule-only reference | 5.26 | 3.27 | 0.815 | 297 |
| 7 | [simulated] Model | 0.98 | 0.43 | 0.767 | 227 |
| 7 | [simulated] Current-delay baseline | 2.13 | 1.42 | 0.899 | 227 |
| 7 | [simulated] Schedule-only reference | 3.62 | 2.33 | 0.833 | 228 |
| 8 | [simulated] Model | 1.11 | 0.42 | 0.741 | 158 |
| 8 | [simulated] Current-delay baseline | 2.11 | 1.35 | 0.873 | 158 |
| 8 | [simulated] Schedule-only reference | 3.31 | 2.32 | 0.849 | 159 |
| 9 | [simulated] Model | 0.97 | 0.39 | 0.763 | 114 |
| 9 | [simulated] Current-delay baseline | 1.81 | 1.10 | 0.833 | 114 |
| 9 | [simulated] Schedule-only reference | 2.58 | 1.77 | 0.817 | 115 |
| 10 | [simulated] Model | 0.60 | 0.34 | 0.686 | 70 |
| 10 | [simulated] Current-delay baseline | 1.25 | 0.98 | 0.829 | 70 |
| 10 | [simulated] Schedule-only reference | 1.68 | 1.12 | 0.857 | 70 |
| 11 | [simulated] Model | 0.74 | 0.21 | 0.792 | 24 |
| 11 | [simulated] Current-delay baseline | 1.55 | 0.92 | 0.792 | 24 |
| 11 | [simulated] Schedule-only reference | 1.55 | 0.92 | 0.708 | 24 |

## Feature Importance

[simulated] Mean LightGBM split importance across p10, p50, and p90 models.

| Feature | Mean importance |
|---|---:|
| current_delay_s | 665.7 |
| segment_mean_tt | 522.7 |
| speed_kmh | 393.3 |
| weekday | 206.7 |
| weather_code | 182.7 |
| stops_remaining | 151.0 |
| hour | 118.0 |

## Feature Ablation

[simulated] Ablation retrained without `hour` and `weather_code`; selected parameters on validation: `{'n_estimators': 160, 'learning_rate': 0.1, 'num_leaves': 15, 'min_child_samples': 20}`.
[simulated] Full-feature model MAE gain over current-delay baseline: **2.22 min**.
[simulated] Ablated model MAE: **1.95 min**; gain over baseline: **2.10 min** (94.9% of the full-feature gain remains).
[simulated] Gains from `hour` and `weather_code` may reflect the simulator's own rules.

## Evaluation Notes

[simulated] Model predictions: **3388** fresh cases; current-delay baseline predictions: **3388** cases; schedule reference: **3397** cases.
[simulated] Model test coverage (0.725) is below current-delay baseline coverage (0.832).
[simulated] Quantiles are sorted at prediction time to enforce p10 <= p50 <= p90.
[simulated] Feature history and baseline error quantiles use training days only; model training uses fresh records only.
