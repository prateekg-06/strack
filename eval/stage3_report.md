# Stage 3 Decision Evaluation

[simulated] Chronological day split by date: 60% train / 20% validation / 20% test; seed `42`.
[simulated] Test dates: `2025-02-23` through `2025-03-06` (12 test days).
[simulated] Hyperparameters selected on 6 validation days; CQR calibration on separate 6 validation days.
[simulated] Fixed config thresholds: p_late_alert=`0.6`, p_late_heads_up=`0.35`, cooldown_s=`600`, delay escalation=`20` min, offline escalation=`600` s. No thresholds were tuned on test.
[simulated] Validation model MAE on tuning split: **1.04 min**; calibrated ETA range adjustment: **0.08 min**.

Late means actual arrival strictly after the configured `window_end`.
A parent alert is `heads_up` or `delay_alert`; dispatcher escalations and `status_unknown` are excluded from parent-alert precision/recall.
Simulated parent-week denominator uses unique bus/stop/ISO-week combinations.

| Predictor | Alert precision | Alert recall | Alerts per parent per week | Median lead time (min) | Alert count |
|---|---:|---:|---:|---:|---:|
| [simulated] Stage 3 calibrated model | 0.870 | 0.909 | 3.74 | 20.67 | 629 |
| [simulated] Naive schedule-only ETA > window | 0.000 | 0.000 | 0.00 | n/a | 0 |
| [simulated] Naive current-delay baseline ETA > window | 1.000 | 0.779 | 1.58 | 9.83 | 265 |

## [simulated] Overall

| Predictor | Alert precision | Alert recall | Alerts per parent per week | Median lead time (min) | Alert count |
|---|---:|---:|---:|---:|---:|
| [simulated] Stage 3 calibrated model | 0.870 | 0.909 | 3.74 | 20.67 | 629 |
| [simulated] Naive schedule-only ETA > window | 0.000 | 0.000 | 0.00 | n/a | 0 |
| [simulated] Naive current-delay baseline ETA > window | 1.000 | 0.779 | 1.58 | 9.83 | 265 |
### [simulated] Overall p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1569 | 0.080 |
| [simulated] 0.2-0.4 | 287 | 0.192 |
| [simulated] 0.4-0.6 | 138 | 0.435 |
| [simulated] 0.6-0.8 | 74 | 0.703 |
| [simulated] 0.8-1.0 | 1320 | 0.994 |

## [simulated] Runs with incident

| Predictor | Alert precision | Alert recall | Alerts per parent per week | Median lead time (min) | Alert count |
|---|---:|---:|---:|---:|---:|
| [simulated] Stage 3 calibrated model | 0.914 | 0.768 | 1.83 | 24.50 | 152 |
| [simulated] Naive schedule-only ETA > window | 0.000 | 0.000 | 0.00 | n/a | 0 |
| [simulated] Naive current-delay baseline ETA > window | 1.000 | 0.829 | 1.33 | 11.25 | 110 |
### [simulated] Runs with incident p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 209 | 0.493 |
| [simulated] 0.2-0.4 | 60 | 0.433 |
| [simulated] 0.4-0.6 | 27 | 0.519 |
| [simulated] 0.6-0.8 | 15 | 0.733 |
| [simulated] 0.8-1.0 | 400 | 0.998 |

## [simulated] Runs without incident

| Predictor | Alert precision | Alert recall | Alerts per parent per week | Median lead time (min) | Alert count |
|---|---:|---:|---:|---:|---:|
| [simulated] Stage 3 calibrated model | 0.855 | 0.987 | 3.02 | 20.08 | 477 |
| [simulated] Naive schedule-only ETA > window | 0.000 | 0.000 | 0.00 | n/a | 0 |
| [simulated] Naive current-delay baseline ETA > window | 1.000 | 0.752 | 0.98 | 9.67 | 155 |
### [simulated] Runs without incident p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1360 | 0.016 |
| [simulated] 0.2-0.4 | 227 | 0.128 |
| [simulated] 0.4-0.6 | 111 | 0.414 |
| [simulated] 0.6-0.8 | 59 | 0.695 |
| [simulated] 0.8-1.0 | 920 | 0.992 |

## [simulated] Limits

[simulated] The simulator supplies no child boarding events, so the evaluator uses `waiting` for pickup and `on_bus` for drop-off; child-status-dependent branches are covered by unit tests.
[simulated] The schedule-only naive rule compares scheduled p50 with a window ending after scheduled time; this policy may therefore produce no alerts.
[simulated] Incident splits use incidents.parquet only for evaluation labels; incident status is never passed to Stage 3 or used as a model feature.
