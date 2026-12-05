# Stage 2 Model Evaluation

[simulated] Chronological day split: 60% train / 20% validation / 20% test; seed `42`.
[simulated] Test dates: `2025-02-23` through `2025-03-06`.
[simulated] Training days: **36**; validation days: **12**; test days: **12**.
[simulated] Hyperparameter-selection validation days: **6**; conformal calibration validation days: **6**.
[simulated] Validation selected-model MAE: **1.02 min** on 1639 fresh cases; current-delay baseline MAE: **3.30 min**.
[simulated] Selected parameters (validation only): `{'n_estimators': 160, 'learning_rate': 0.05, 'num_leaves': 15, 'min_child_samples': 20}`.
[simulated] Residual design rule, applied on validation tuning days only: enable `stage2.use_residual` only if residual incident-run MAE is lower than the original model's and residual no-incident MAE is no more than 0.1 min worse than the original model's.
[simulated] Validation rule passed: `stage2.use_residual=true`.
[simulated] Validation incident MAE, original/residual: 4.27/4.19 min; no-incident MAE: 0.70/0.69 min.
[simulated] `stage2.use_model=true`: validation model MAE beats the current-delay baseline by 2.28 min.
[simulated] Conformal target from config: **0.80**; validation-only CQR adjustment: **0.08 min** (1689 calibration cases).
[simulated] Calibration-split coverage: **0.761** before and **0.800** after calibration (original design); residual-design calibration coverage: **0.728** before and **0.800** after.

## [simulated] One-time Test Results

MAE and median absolute error are minutes; coverage is actual arrivals within p10-p90.

| Predictor | MAE | Median AE | P10-P90 coverage | N |
|---|---:|---:|---:|---:|
| [simulated] Model, uncalibrated | 1.83 | 0.60 | 0.725 | 3388 |
| [simulated] Model, calibrated | 1.83 | 0.60 | 0.755 | 3388 |
| [simulated] Current-delay baseline | 4.05 | 2.17 | 0.832 | 3388 |
| [simulated] Schedule-only reference | 6.94 | 4.33 | 0.813 | 3397 |

## [simulated] Test Coverage Before and After Calibration

| Stops remaining | Model before | Model after | Current-delay baseline | Schedule-only |
|---:|---:|---:|---:|---:|
| All | 0.725 | 0.755 | 0.832 | 0.813 |
| 1 | 0.750 | 0.776 | 0.829 | 0.812 |
| 2 | 0.734 | 0.754 | 0.838 | 0.810 |
| 3 | 0.727 | 0.745 | 0.818 | 0.798 |
| 4 | 0.680 | 0.715 | 0.831 | 0.794 |
| 5 | 0.698 | 0.731 | 0.810 | 0.827 |
| 6 | 0.699 | 0.750 | 0.807 | 0.815 |
| 7 | 0.767 | 0.793 | 0.899 | 0.833 |
| 8 | 0.741 | 0.785 | 0.873 | 0.849 |
| 9 | 0.763 | 0.789 | 0.833 | 0.817 |
| 10 | 0.686 | 0.771 | 0.829 | 0.857 |
| 11 | 0.792 | 0.875 | 0.792 | 0.708 |

## [simulated] Incident-Stratified Model vs Baseline

Incident status is joined from the evaluation-only incidents table (the `incidents.parquet` schema) by bus and date; it is never a feature.

| Run group | Stops remaining | Model MAE (min) | Current-delay baseline MAE (min) | N |
|---|---:|---:|---:|---:|
| [simulated] Runs with incident | 1 | 7.93 | 11.23 | 131 |
| [simulated] Runs with incident | 2-3 | 6.82 | 9.94 | 221 |
| [simulated] Runs with incident | 4+ | 5.36 | 6.94 | 359 |
| [simulated] Runs without incident | 1 | 0.72 | 3.75 | 506 |
| [simulated] Runs without incident | 2-3 | 0.70 | 3.35 | 846 |
| [simulated] Runs without incident | 4+ | 0.58 | 2.13 | 1325 |

## [simulated] Test Results by Stops Remaining

| Stops remaining | Predictor | MAE (min) | Median AE (min) | P10-P90 coverage | N |
|---:|---|---:|---:|---:|---:|
| 1 | [simulated] Model, uncalibrated | 2.21 | 0.70 | 0.750 | 637 |
| 1 | [simulated] Model, calibrated | 2.21 | 0.70 | 0.776 | 637 |
| 1 | [simulated] Current-delay baseline | 5.29 | 3.07 | 0.829 | 637 |
| 1 | [simulated] Schedule-only reference | 9.57 | 8.88 | 0.812 | 638 |
| 2 | [simulated] Model, uncalibrated | 1.93 | 0.67 | 0.734 | 568 |
| 2 | [simulated] Model, calibrated | 1.93 | 0.67 | 0.754 | 568 |
| 2 | [simulated] Current-delay baseline | 4.81 | 2.89 | 0.838 | 568 |
| 2 | [simulated] Schedule-only reference | 8.62 | 7.47 | 0.810 | 569 |
| 3 | [simulated] Model, uncalibrated | 2.02 | 0.69 | 0.727 | 499 |
| 3 | [simulated] Model, calibrated | 2.02 | 0.69 | 0.745 | 499 |
| 3 | [simulated] Current-delay baseline | 4.60 | 2.53 | 0.818 | 499 |
| 3 | [simulated] Schedule-only reference | 7.91 | 6.25 | 0.798 | 500 |
| 4 | [simulated] Model, uncalibrated | 1.93 | 0.74 | 0.680 | 431 |
| 4 | [simulated] Model, calibrated | 1.93 | 0.74 | 0.715 | 431 |
| 4 | [simulated] Current-delay baseline | 4.03 | 2.32 | 0.831 | 431 |
| 4 | [simulated] Schedule-only reference | 6.87 | 4.85 | 0.794 | 432 |
| 5 | [simulated] Model, uncalibrated | 2.03 | 0.62 | 0.698 | 364 |
| 5 | [simulated] Model, calibrated | 2.03 | 0.62 | 0.731 | 364 |
| 5 | [simulated] Current-delay baseline | 3.88 | 1.99 | 0.810 | 364 |
| 5 | [simulated] Schedule-only reference | 6.22 | 3.98 | 0.827 | 365 |
| 6 | [simulated] Model, uncalibrated | 1.89 | 0.59 | 0.699 | 296 |
| 6 | [simulated] Model, calibrated | 1.89 | 0.59 | 0.750 | 296 |
| 6 | [simulated] Current-delay baseline | 3.44 | 1.95 | 0.807 | 296 |
| 6 | [simulated] Schedule-only reference | 5.26 | 3.27 | 0.815 | 297 |
| 7 | [simulated] Model, uncalibrated | 0.98 | 0.43 | 0.767 | 227 |
| 7 | [simulated] Model, calibrated | 0.98 | 0.43 | 0.793 | 227 |
| 7 | [simulated] Current-delay baseline | 2.13 | 1.42 | 0.899 | 227 |
| 7 | [simulated] Schedule-only reference | 3.62 | 2.33 | 0.833 | 228 |
| 8 | [simulated] Model, uncalibrated | 1.11 | 0.42 | 0.741 | 158 |
| 8 | [simulated] Model, calibrated | 1.11 | 0.42 | 0.785 | 158 |
| 8 | [simulated] Current-delay baseline | 2.11 | 1.35 | 0.873 | 158 |
| 8 | [simulated] Schedule-only reference | 3.31 | 2.32 | 0.849 | 159 |
| 9 | [simulated] Model, uncalibrated | 0.97 | 0.39 | 0.763 | 114 |
| 9 | [simulated] Model, calibrated | 0.97 | 0.39 | 0.789 | 114 |
| 9 | [simulated] Current-delay baseline | 1.81 | 1.10 | 0.833 | 114 |
| 9 | [simulated] Schedule-only reference | 2.58 | 1.77 | 0.817 | 115 |
| 10 | [simulated] Model, uncalibrated | 0.60 | 0.34 | 0.686 | 70 |
| 10 | [simulated] Model, calibrated | 0.60 | 0.34 | 0.771 | 70 |
| 10 | [simulated] Current-delay baseline | 1.25 | 0.98 | 0.829 | 70 |
| 10 | [simulated] Schedule-only reference | 1.68 | 1.12 | 0.857 | 70 |
| 11 | [simulated] Model, uncalibrated | 0.74 | 0.21 | 0.792 | 24 |
| 11 | [simulated] Model, calibrated | 0.74 | 0.21 | 0.875 | 24 |
| 11 | [simulated] Current-delay baseline | 1.55 | 0.92 | 0.792 | 24 |
| 11 | [simulated] Schedule-only reference | 1.55 | 0.92 | 0.708 | 24 |

## [simulated] Feature Availability and Leakage Controls

[simulated] Model features are emitted only for fresh records. Features use prediction-time data or training history already observed by that time:
- [simulated] `hour`: UTC hour derived from prediction_time.
- [simulated] `weekday`: UTC weekday derived from prediction_time.
- [simulated] `speed_kmh`: Speed on the latest GPS ping with ts <= prediction_time.
- [simulated] `stops_remaining`: Known route stop sequence: target index to final stop.
- [simulated] `segment_mean_tt`: Mean travel time for this route/from-stop/to-stop key, from training-split observations whose observed_at <= prediction_time.
- [simulated] `weather_code`: Simulator's per-day weather table, available at the start of the run date; evaluation-only source, not a future outcome.
- [simulated] `current_delay_s`: Delay at the last passed stop, computed only from GPS pings with ts <= prediction_time.
- [simulated] `data_state`: trust assessment of pings available at prediction_time; non-fresh rows are excluded from model fitting and prediction and use baseline/none.
[simulated] Regression test result: PASS. Removing or shuffling every ping after prediction_time leaves model predictions unchanged.
[simulated] Shuffled-training-target sanity check MAE: **4.85 min**; schedule-only reference on the same fresh test cases: **6.95 min**.
[simulated] Investigation controls: train target median **4.00 min**, test actual-delay median **4.37 min**, shuffled-model p50 offset median/std **4.03/0.50 min**, max absolute feature/shuffled-target correlation **0.013**.
[simulated] Constant train-median-offset predictor test MAE: **4.78 min**.
[simulated] Shuffled-target MAE beats schedule-only, so the negative control triggers. Investigation: the constant training-median offset also beats schedule-only (MAE 4.78 min), the shuffled model is only 0.07 min worse than that constant, its p50 offset centers on the train median, and maximum absolute feature/shuffled-target correlation is 0.013. This points to the schedule-only reference's zero p50 offset versus the simulator's positive delay bias, not useful information surviving target shuffling. The raw negative control still fails its requested no-better-than-schedule criterion.
[simulated] Segment means and baseline empirical errors use training-split observations only; validation tuning and calibration are separated by day; test data is not used for either.

## [simulated] Test Fallback Sources

| ETA source | Count | Share of test cases |
|---|---:|---:|
| [simulated] model | 3388 | 0.997 |
| [simulated] baseline | 0 | 0.000 |
| [simulated] none | 9 | 0.003 |

[simulated] Fallback detail by reason:

- [simulated] `no_usable_data`: 9

## [simulated] Feature Importance

Mean LightGBM split importance across p10, p50, and p90 models.

| Feature | Mean importance |
|---|---:|
| [simulated] speed_kmh | 552.3 |
| [simulated] segment_mean_tt | 494.7 |
| [simulated] current_delay_s | 441.7 |
| [simulated] weekday | 276.0 |
| [simulated] weather_code | 205.0 |
| [simulated] hour | 146.3 |
| [simulated] stops_remaining | 124.0 |

## [simulated] Feature Ablation

Ablation retrained without `hour` and `weather_code`; selected parameters on validation: `{'n_estimators': 160, 'learning_rate': 0.05, 'num_leaves': 15, 'min_child_samples': 20}`.
Full-feature model MAE gain over current-delay baseline: **2.22 min**.
Ablated model MAE: **1.95 min**; gain over baseline: **2.10 min** (94.7% of the full-feature gain remains).
Gains from `hour` and `weather_code` may reflect the simulator's own rules.

## Evaluation Notes

[simulated] Test has **3388** fresh model predictions and **3388** current-delay baseline predictions; schedule-only reference covers **3397** cases.
[simulated] Model test coverage (0.725) is below current-delay baseline coverage (0.832) before calibration.
[simulated] Quantiles are sorted at prediction time to enforce p10 <= p50 <= p90.

## [simulated] Original vs Residual Incident Experiment

[simulated] Validation-selected runtime design: **residual target**. Incident metadata was used only for the validation design comparison and TEST reporting; it was excluded from every feature matrix.
[simulated] Coverage below is after each design's separate validation-only split-conformal calibration; MAE is the calibrated model p50 (unchanged by range expansion). Non-fresh cases use the current-delay baseline or no ETA.

| Test group | Design | MAE (min) | P10-P90 coverage | Stage 3 precision | Stage 3 recall | Alerts / parent-week | N |
|---|---|---:|---:|---:|---:|---:|---:|
| [simulated] Overall | Original model | 1.83 | 0.755 | 0.870 | 0.909 | 3.74 | 3388 |
| [simulated] Overall | Residual model | 1.72 | 0.802 | 0.887 | 0.913 | 3.68 | 3388 |
| [simulated] Overall | Current-delay baseline | 4.05 | 0.832 | 1.000 | 0.779 | 1.58 | 3388 |
| [simulated] Incident runs | Original model | 6.29 | 0.457 | 0.914 | 0.768 | 1.83 | 711 |
| [simulated] Incident runs | Residual model | 5.83 | 0.520 | 0.921 | 0.768 | 1.82 | 711 |
| [simulated] Incident runs | Current-delay baseline | 8.66 | 0.563 | 1.000 | 0.829 | 1.33 | 711 |
| [simulated] No-incident runs | Original model | 0.65 | 0.835 | 0.855 | 0.987 | 3.02 | 2677 |
| [simulated] No-incident runs | Residual model | 0.63 | 0.877 | 0.876 | 0.993 | 2.96 | 2677 |
| [simulated] No-incident runs | Current-delay baseline | 2.82 | 0.903 | 1.000 | 0.752 | 0.98 | 2677 |

Stage 3 model rows use the configured Stage 3 thresholds and the calibrated p10/p50/p90 forecasts. The current-delay baseline comparator is the naive rule that alerts when its p50 exceeds the configured window, with the configured cooldown. Parent-week denominator is distinct bus/stop/week because the simulated data has no parent identifier.

## [simulated] Incident Start-Time Diagnostic (TEST only)

Incident start timestamps are evaluation-only. Pre/post membership is based on prediction_time relative to the incident's earliest start_ts.

| Prediction group | N | Original MAE | Residual MAE | Baseline MAE | Original Stage 3 recall | Residual Stage 3 recall | Naive current-delay recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| [simulated] Before incident start | 489 | 7.87 | 7.86 | 11.01 | 0.507 | 0.493 | 0.225 |
| [simulated] After incident start | 222 | 2.82 | 1.35 | 3.49 | 0.583 | 0.583 | 0.983 |
