# Stage 3 Decision Evaluation

[simulated] Day split: 60% train / 20% validation / 20% test; seed `42`.
[simulated] TEST dates: `2025-02-23` through `2025-03-06`.
[simulated] Validation split is divided into 6 tuning days and 6 conformal calibration days.
[simulated] Model MAE on tuning validation: **1.04 min**; calibrated range expansion from calibration days: **0.08 min**.

Late means actual arrival strictly after the configured `window_end`. A parent alert is `delay_alert` or `heads_up`; `status_unknown` and dispatcher escalation are not parent alerts.
Parent-week frequency divides alert count by unique bus/stop/ISO-week combinations.

## [simulated] Threshold choice rule (defined before TEST)

Choose from the fixed threshold sweep using VALIDATION days only: the threshold whose alerts per parent-week is closest to the current-delay naive validation rate (**1.88**). Ties prefer higher recall, then the threshold closest to the configured value, then the higher threshold. Evaluate TEST at this selected threshold and the unchanged configured threshold (`0.6`). Do not alter config thresholds or use TEST for threshold selection. The validation-selected value is reported only for evaluation and is not written into config.
[simulated] Closest validation rate achieved: **5.33 alerts/parent-week**, 3.46 from the naive current-delay target; the fixed `p_late_heads_up` rule keeps combined alerts above that target across the sweep.

| Predictor threshold | Precision | Recall | Alerts per parent-week |
|---|---:|---:|---:|
| [simulated] p_late >= 0.10 | 0.733 | 0.985 | 6.72 |
| [simulated] p_late >= 0.15 | 0.767 | 0.985 | 6.40 |
| [simulated] p_late >= 0.20 | 0.799 | 0.976 | 6.10 |
| [simulated] p_late >= 0.25 | 0.838 | 0.976 | 5.72 |
| [simulated] p_late >= 0.30 | 0.860 | 0.976 | 5.55 |
| [simulated] p_late >= 0.35 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.40 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.45 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.50 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.55 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.60 (validation-selected) | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.65 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.70 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.75 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.80 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.85 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.90 | 0.889 | 0.976 | 5.33 |
| [simulated] p_late >= 0.95 | 0.889 | 0.976 | 5.33 |

## [simulated] Overall TEST comparison

| Predictor | Precision | Recall | Alerts per parent-week | Median lead (min) | >=5 min early share | Alert count |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] Model, configured p_late >= 0.60 | 0.870 | 0.909 | 3.74 | 29.58 | 0.887 | 629 |
| [simulated] Model, validation-selected p_late >= 0.60 | 0.870 | 0.909 | 3.74 | 29.58 | 0.887 | 629 |
| [simulated] Naive schedule + train-median delay | 0.000 | 0.000 | 0.00 | n/a | 0.000 | 0 |
| [simulated] Naive current-delay baseline | 1.000 | 0.779 | 1.58 | 12.00 | 0.645 | 265 |

## [simulated] Action-specific TEST metrics

| Model threshold / action | Precision | Recall | Alerts per parent-week | Count |
|---|---:|---:|---:|---:|
| [simulated] Configured 0.60: delay_alert | 0.977 | 0.870 | 3.12 | 525 |
| [simulated] Configured 0.60: heads_up | 0.327 | 0.121 | 0.62 | 104 |
| [simulated] Configured 0.60: combined parent alerts | 0.870 | 0.909 | 3.74 | 629 |
| [simulated] Validation-selected 0.60: delay_alert | 0.977 | 0.870 | 3.12 | 525 |
| [simulated] Validation-selected 0.60: heads_up | 0.327 | 0.121 | 0.62 | 104 |
| [simulated] Validation-selected 0.60: combined parent alerts | 0.870 | 0.909 | 3.74 | 629 |

## [simulated] Lead time by stops remaining

### [simulated] Model at configured threshold

| Stops remaining | Median lead time (min) | True-late cases alerted >=5 min early |
|---|---:|---:|
| [simulated] 1 | 39.42 | 0.956 |
| [simulated] 2-3 | 34.17 | 0.939 |
| [simulated] 4+ | 24.17 | 0.817 |

### [simulated] Model at validation-selected threshold

| Stops remaining | Median lead time (min) | True-late cases alerted >=5 min early |
|---|---:|---:|
| [simulated] 1 | 39.42 | 0.956 |
| [simulated] 2-3 | 34.17 | 0.939 |
| [simulated] 4+ | 24.17 | 0.817 |

### [simulated] Naive current-delay baseline

| Stops remaining | Median lead time (min) | True-late cases alerted >=5 min early |
|---|---:|---:|
| [simulated] 1 | 18.33 | 0.844 |
| [simulated] 2-3 | 15.00 | 0.768 |
| [simulated] 4+ | 7.33 | 0.462 |

## [simulated] Runs with incident

| Predictor | Precision | Recall | Alerts per parent-week | Median lead (min) | >=5 min early share | Alert count |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] Model configured 0.60 | 0.914 | 0.768 | 1.83 | 30.00 | 0.707 | 152 |
| [simulated] Model validation-selected 0.60 | 0.914 | 0.768 | 1.83 | 30.00 | 0.707 | 152 |
| [simulated] Schedule + train-median delay | 0.000 | 0.000 | 0.00 | n/a | 0.000 | 0 |
| [simulated] Current-delay baseline | 1.000 | 0.829 | 1.33 | 13.58 | 0.683 | 110 |
### [simulated] Runs with incident, Model configured threshold p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 209 | 0.493 |
| [simulated] 0.2-0.4 | 60 | 0.433 |
| [simulated] 0.4-0.6 | 27 | 0.519 |
| [simulated] 0.6-0.8 | 15 | 0.733 |
| [simulated] 0.8-1.0 | 400 | 0.998 |
### [simulated] Runs with incident, Model validation-selected threshold p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 209 | 0.493 |
| [simulated] 0.2-0.4 | 60 | 0.433 |
| [simulated] 0.4-0.6 | 27 | 0.519 |
| [simulated] 0.6-0.8 | 15 | 0.733 |
| [simulated] 0.8-1.0 | 400 | 0.998 |
## [simulated] Runs without incident

| Predictor | Precision | Recall | Alerts per parent-week | Median lead (min) | >=5 min early share | Alert count |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] Model configured 0.60 | 0.855 | 0.987 | 3.02 | 29.50 | 0.987 | 477 |
| [simulated] Model validation-selected 0.60 | 0.855 | 0.987 | 3.02 | 29.50 | 0.987 | 477 |
| [simulated] Schedule + train-median delay | 0.000 | 0.000 | 0.00 | n/a | 0.000 | 0 |
| [simulated] Current-delay baseline | 1.000 | 0.752 | 0.98 | 10.92 | 0.624 | 155 |
### [simulated] Runs without incident, Model configured threshold p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1360 | 0.016 |
| [simulated] 0.2-0.4 | 227 | 0.128 |
| [simulated] 0.4-0.6 | 111 | 0.414 |
| [simulated] 0.6-0.8 | 59 | 0.695 |
| [simulated] 0.8-1.0 | 920 | 0.992 |
### [simulated] Runs without incident, Model validation-selected threshold p_late calibration

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1360 | 0.016 |
| [simulated] 0.2-0.4 | 227 | 0.128 |
| [simulated] 0.4-0.6 | 111 | 0.414 |
| [simulated] 0.6-0.8 | 59 | 0.695 |
| [simulated] 0.8-1.0 | 920 | 0.992 |
## [simulated] TEST p_late calibration (configured model threshold)

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1569 | 0.080 |
| [simulated] 0.2-0.4 | 287 | 0.192 |
| [simulated] 0.4-0.6 | 138 | 0.435 |
| [simulated] 0.6-0.8 | 74 | 0.703 |
| [simulated] 0.8-1.0 | 1320 | 0.994 |

## [simulated] Limits

The simulator supplies no child boarding events, so the evaluator uses `waiting` for pickup and `on_bus` for drop-off; child-status-dependent branches are covered by decision tests.
The schedule naive reference is scheduled arrival plus the training-only median actual-minus-scheduled delay. Incident labels are evaluation-only from incidents.parquet and never passed as Stage 3 input.
