# Stage 3 Decision Evaluation

[simulated] Day split: 60% train / 20% validation / 20% test; seed `42`.
[simulated] TEST dates: `2025-02-23` through `2025-03-06`.
[simulated] Validation split is divided into 6 tuning days and 6 conformal calibration days.
[simulated] Stage 2 model uses residual target: `True`.
[simulated] Model MAE on tuning validation: **1.02 min**; calibrated range expansion from calibration days: **0.16 min**.

Late means actual arrival strictly after the configured `window_end`. A parent alert is `delay_alert` or `heads_up`; `status_unknown` and dispatcher escalation are not parent alerts.
Parent-week frequency divides alert count by unique bus/stop/ISO-week combinations.

## [simulated] Threshold choice rule (defined before TEST)

Sweep p_late_alert from 0.40 to 0.90 and p_late_heads_up from 0.20 to 0.60 (in 0.05 increments, always requiring heads-up < alert), with the visible-delay rule enabled. Select the pair with highest validation recall subject to precision >= 0.80 and alerts/parent-week <= 3.0. Ties prefer higher precision, then fewer alerts, then higher thresholds. If none qualifies, keep configured values. This rule is applied before the single TEST evaluation; TEST does not influence selection.
[simulated] No validation pair qualified; configured values were retained.
## [simulated] Validation-only two-threshold sweep

[simulated] The visible-delay rule is enabled for every validation candidate. Before computing TEST metrics, choose the pair with the highest combined parent-alert recall among pairs with precision >= 0.80 and alerts/parent-week <= 3.0. Ties prefer higher precision, then fewer alerts/parent-week, then the higher alert threshold and higher heads-up threshold. If no pair qualifies, retain both configured values. TEST does not affect selection.

| p_late_alert | p_late_heads_up | Combined precision | Combined recall | Combined alerts / parent-week | delay_alert precision | delay_alert recall | delay_alerts / parent-week |
|---:|---:|---:|---:|---:|---:|---:|---:|
| [simulated] 0.40 | 0.20 | 0.816 | 0.976 | 5.93 | 0.934 | 0.956 | 5.00 |
| [simulated] 0.40 | 0.25 | 0.839 | 0.976 | 5.76 | 0.934 | 0.956 | 5.01 |
| [simulated] 0.40 | 0.30 | 0.877 | 0.976 | 5.46 | 0.933 | 0.961 | 5.03 |
| [simulated] 0.40 | 0.35 | 0.908 | 0.966 | 5.23 | 0.930 | 0.961 | 5.07 |
| [simulated] 0.45 | 0.20 | 0.816 | 0.976 | 5.93 | 0.945 | 0.941 | 4.88 |
| [simulated] 0.45 | 0.25 | 0.839 | 0.976 | 5.76 | 0.945 | 0.941 | 4.89 |
| [simulated] 0.45 | 0.30 | 0.877 | 0.976 | 5.46 | 0.945 | 0.946 | 4.90 |
| [simulated] 0.45 | 0.35 | 0.908 | 0.966 | 5.23 | 0.945 | 0.946 | 4.91 |
| [simulated] 0.45 | 0.40 | 0.923 | 0.966 | 5.13 | 0.942 | 0.951 | 4.96 |
| [simulated] 0.50 | 0.20 | 0.816 | 0.976 | 5.93 | 0.969 | 0.922 | 4.66 |
| [simulated] 0.50 | 0.25 | 0.839 | 0.976 | 5.76 | 0.969 | 0.922 | 4.66 |
| [simulated] 0.50 | 0.30 | 0.877 | 0.976 | 5.46 | 0.969 | 0.927 | 4.67 |
| [simulated] 0.50 | 0.35 | 0.908 | 0.966 | 5.23 | 0.968 | 0.927 | 4.69 |
| [simulated] 0.50 | 0.40 | 0.923 | 0.966 | 5.13 | 0.966 | 0.932 | 4.71 |
| [simulated] 0.50 | 0.45 | 0.939 | 0.956 | 4.99 | 0.968 | 0.932 | 4.71 |
| [simulated] 0.55 | 0.20 | 0.816 | 0.976 | 5.93 | 0.973 | 0.922 | 4.60 |
| [simulated] 0.55 | 0.25 | 0.839 | 0.976 | 5.76 | 0.973 | 0.922 | 4.60 |
| [simulated] 0.55 | 0.30 | 0.877 | 0.976 | 5.46 | 0.973 | 0.922 | 4.60 |
| [simulated] 0.55 | 0.35 | 0.908 | 0.966 | 5.23 | 0.975 | 0.917 | 4.59 |
| [simulated] 0.55 | 0.40 | 0.923 | 0.966 | 5.13 | 0.973 | 0.922 | 4.62 |
| [simulated] 0.55 | 0.45 | 0.939 | 0.956 | 4.99 | 0.973 | 0.922 | 4.62 |
| [simulated] 0.55 | 0.50 | 0.964 | 0.941 | 4.77 | 0.969 | 0.927 | 4.67 |
| [simulated] 0.60 | 0.20 | 0.816 | 0.976 | 5.93 | 0.982 | 0.907 | 4.51 |
| [simulated] 0.60 | 0.25 | 0.839 | 0.976 | 5.76 | 0.982 | 0.902 | 4.50 |
| [simulated] 0.60 | 0.30 | 0.877 | 0.976 | 5.46 | 0.982 | 0.902 | 4.49 |
| [simulated] 0.60 | 0.35 | 0.908 | 0.966 | 5.23 | 0.982 | 0.902 | 4.50 |
| [simulated] 0.60 | 0.40 | 0.923 | 0.966 | 5.13 | 0.982 | 0.907 | 4.52 |
| [simulated] 0.60 | 0.45 | 0.939 | 0.956 | 4.99 | 0.982 | 0.907 | 4.52 |
| [simulated] 0.60 | 0.50 | 0.964 | 0.941 | 4.77 | 0.982 | 0.912 | 4.54 |
| [simulated] 0.60 | 0.55 | 0.970 | 0.937 | 4.71 | 0.982 | 0.927 | 4.58 |
| [simulated] 0.65 | 0.20 | 0.816 | 0.976 | 5.93 | 0.986 | 0.888 | 4.42 |
| [simulated] 0.65 | 0.25 | 0.839 | 0.976 | 5.76 | 0.986 | 0.888 | 4.42 |
| [simulated] 0.65 | 0.30 | 0.877 | 0.976 | 5.46 | 0.986 | 0.888 | 4.41 |
| [simulated] 0.65 | 0.35 | 0.908 | 0.966 | 5.23 | 0.986 | 0.888 | 4.42 |
| [simulated] 0.65 | 0.40 | 0.923 | 0.966 | 5.13 | 0.986 | 0.888 | 4.42 |
| [simulated] 0.65 | 0.45 | 0.939 | 0.956 | 4.99 | 0.986 | 0.883 | 4.41 |
| [simulated] 0.65 | 0.50 | 0.964 | 0.941 | 4.77 | 0.984 | 0.883 | 4.44 |
| [simulated] 0.65 | 0.55 | 0.970 | 0.937 | 4.71 | 0.984 | 0.888 | 4.46 |
| [simulated] 0.65 | 0.60 | 0.981 | 0.937 | 4.62 | 0.984 | 0.893 | 4.47 |
| [simulated] 0.70 | 0.20 | 0.816 | 0.976 | 5.93 | 0.988 | 0.868 | 4.35 |
| [simulated] 0.70 | 0.25 | 0.839 | 0.976 | 5.76 | 0.988 | 0.868 | 4.35 |
| [simulated] 0.70 | 0.30 | 0.877 | 0.976 | 5.46 | 0.988 | 0.868 | 4.34 |
| [simulated] 0.70 | 0.35 | 0.908 | 0.966 | 5.23 | 0.988 | 0.868 | 4.35 |
| [simulated] 0.70 | 0.40 | 0.923 | 0.966 | 5.13 | 0.988 | 0.873 | 4.36 |
| [simulated] 0.70 | 0.45 | 0.939 | 0.956 | 4.99 | 0.988 | 0.868 | 4.35 |
| [simulated] 0.70 | 0.50 | 0.964 | 0.941 | 4.77 | 0.988 | 0.868 | 4.36 |
| [simulated] 0.70 | 0.55 | 0.970 | 0.937 | 4.71 | 0.988 | 0.863 | 4.36 |
| [simulated] 0.70 | 0.60 | 0.981 | 0.937 | 4.62 | 0.988 | 0.868 | 4.38 |
| [simulated] 0.75 | 0.20 | 0.816 | 0.976 | 5.93 | 0.989 | 0.849 | 4.25 |
| [simulated] 0.75 | 0.25 | 0.839 | 0.976 | 5.76 | 0.990 | 0.854 | 4.26 |
| [simulated] 0.75 | 0.30 | 0.877 | 0.976 | 5.46 | 0.989 | 0.854 | 4.25 |
| [simulated] 0.75 | 0.35 | 0.908 | 0.966 | 5.23 | 0.989 | 0.854 | 4.25 |
| [simulated] 0.75 | 0.40 | 0.923 | 0.966 | 5.13 | 0.990 | 0.859 | 4.26 |
| [simulated] 0.75 | 0.45 | 0.939 | 0.956 | 4.99 | 0.989 | 0.854 | 4.25 |
| [simulated] 0.75 | 0.50 | 0.964 | 0.941 | 4.77 | 0.989 | 0.849 | 4.25 |
| [simulated] 0.75 | 0.55 | 0.970 | 0.937 | 4.71 | 0.990 | 0.849 | 4.26 |
| [simulated] 0.75 | 0.60 | 0.981 | 0.937 | 4.62 | 0.990 | 0.849 | 4.27 |
| [simulated] 0.80 | 0.20 | 0.816 | 0.976 | 5.93 | 0.996 | 0.805 | 4.06 |
| [simulated] 0.80 | 0.25 | 0.839 | 0.976 | 5.76 | 0.996 | 0.810 | 4.07 |
| [simulated] 0.80 | 0.30 | 0.877 | 0.976 | 5.46 | 0.996 | 0.810 | 4.06 |
| [simulated] 0.80 | 0.35 | 0.908 | 0.966 | 5.23 | 0.996 | 0.810 | 4.06 |
| [simulated] 0.80 | 0.40 | 0.923 | 0.966 | 5.13 | 0.996 | 0.815 | 4.07 |
| [simulated] 0.80 | 0.45 | 0.939 | 0.956 | 4.99 | 0.996 | 0.810 | 4.06 |
| [simulated] 0.80 | 0.50 | 0.964 | 0.941 | 4.77 | 0.996 | 0.805 | 4.05 |
| [simulated] 0.80 | 0.55 | 0.970 | 0.937 | 4.71 | 0.996 | 0.810 | 4.06 |
| [simulated] 0.80 | 0.60 | 0.981 | 0.937 | 4.62 | 0.996 | 0.810 | 4.07 |
| [simulated] 0.85 | 0.20 | 0.816 | 0.976 | 5.93 | 0.998 | 0.805 | 4.01 |
| [simulated] 0.85 | 0.25 | 0.839 | 0.976 | 5.76 | 0.998 | 0.810 | 4.02 |
| [simulated] 0.85 | 0.30 | 0.877 | 0.976 | 5.46 | 0.998 | 0.810 | 4.02 |
| [simulated] 0.85 | 0.35 | 0.908 | 0.966 | 5.23 | 0.998 | 0.810 | 4.02 |
| [simulated] 0.85 | 0.40 | 0.923 | 0.966 | 5.13 | 0.998 | 0.815 | 4.03 |
| [simulated] 0.85 | 0.45 | 0.939 | 0.956 | 4.99 | 0.998 | 0.810 | 4.02 |
| [simulated] 0.85 | 0.50 | 0.964 | 0.941 | 4.77 | 0.998 | 0.805 | 4.01 |
| [simulated] 0.85 | 0.55 | 0.970 | 0.937 | 4.71 | 0.998 | 0.805 | 4.01 |
| [simulated] 0.85 | 0.60 | 0.981 | 0.937 | 4.62 | 0.998 | 0.805 | 4.01 |
| [simulated] 0.90 | 0.20 | 0.816 | 0.976 | 5.93 | 0.998 | 0.785 | 3.92 |
| [simulated] 0.90 | 0.25 | 0.839 | 0.976 | 5.76 | 0.998 | 0.790 | 3.93 |
| [simulated] 0.90 | 0.30 | 0.877 | 0.976 | 5.46 | 0.998 | 0.790 | 3.93 |
| [simulated] 0.90 | 0.35 | 0.908 | 0.966 | 5.23 | 0.998 | 0.790 | 3.93 |
| [simulated] 0.90 | 0.40 | 0.923 | 0.966 | 5.13 | 0.998 | 0.795 | 3.94 |
| [simulated] 0.90 | 0.45 | 0.939 | 0.956 | 4.99 | 0.998 | 0.790 | 3.93 |
| [simulated] 0.90 | 0.50 | 0.964 | 0.941 | 4.77 | 0.998 | 0.785 | 3.92 |
| [simulated] 0.90 | 0.55 | 0.970 | 0.937 | 4.71 | 0.998 | 0.785 | 3.92 |
| [simulated] 0.90 | 0.60 | 0.981 | 0.937 | 4.62 | 0.998 | 0.785 | 3.92 |

## [simulated] One-time TEST results

The headline table uses **parent alert** = `heads_up` or `delay_alert`; `escalate` is excluded. The following parent-notified table includes `escalate` because it is assumed to notify the parent that a dispatcher has been alerted.

| Policy | Parent-alert precision | Parent-alert recall | Alerts / parent-week | Median lead (min) | Incident recall before start | Incident recall after start |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] Configured thresholds, visible-delay rule off | 0.887 | 0.913 | 3.68 | 29.17 | 0.493 | 0.583 |
| [simulated] Configured thresholds, visible-delay rule on | 0.887 | 0.913 | 3.68 | 29.17 | 0.493 | 0.583 |
| [simulated] Configured fallback (0.60, 0.35), visible rule on | 0.887 | 0.913 | 3.68 | 29.17 | 0.493 | 0.583 |
| [simulated] Delay_alert-only, configured fallback (0.60, 0.35), visible rule on | 0.987 | 0.870 | 3.10 | 29.50 | 0.451 | 0.583 |
| [simulated] Naive current-delay rule | 1.000 | 0.779 | 1.58 | 12.00 | 0.225 | 0.983 |

### [simulated] Parent-notified metric

| Policy | Precision | Recall | Notifications / parent-week | Median lead (min) | Incident recall before start | Incident recall after start |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] Configured thresholds, visible-delay rule off | 0.900 | 0.965 | 4.18 | 28.67 | 0.493 | 0.983 |
| [simulated] Configured thresholds, visible-delay rule on | 0.900 | 0.965 | 4.18 | 28.67 | 0.493 | 0.983 |
| [simulated] Configured fallback (0.60, 0.35), visible rule on | 0.900 | 0.965 | 4.18 | 28.67 | 0.493 | 0.983 |
| [simulated] Delay_alert-only, configured fallback (0.60, 0.35), visible rule on | 0.988 | 0.926 | 3.61 | 28.75 | 0.451 | 0.983 |
| [simulated] Naive current-delay rule | 1.000 | 0.779 | 1.58 | 12.00 | 0.225 | 0.983 |

### [simulated] Delay_alert-only reporting correction

Delay_alert-only suppresses `heads_up`; it does not suppress escalation. Before the fix, the action filter also excluded `escalate` from the parent-notified metric. Corrected parent-notified values retain both `delay_alert` and `escalate`.

| Metric | Before fix (delay_alert only) | After fix (delay_alert + escalate) |
|---|---:|---:|
| Precision | 0.987 | 0.988 |
| Recall | 0.870 | 0.926 |
| Alerts / parent-week | 3.10 | 3.61 |
| Median lead (min) | 29.50 | 28.75 |
| Incident recall before start | 0.451 | 0.451 |
| Incident recall after start | 0.583 | 0.983 |
## [simulated] TEST action counts on late prediction points

Counts are `decide()` actions, not parent-alert counts. Reported for both configured-threshold model policies so escalation precedence is visible.

| Run group | Visible-delay rule | Late points | none | heads_up | delay_alert | status_unknown | escalate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [simulated] Incident before start | off | 331 | 250 | 9 | 72 | 0 | 0 |
| [simulated] Incident before start | on | 331 | 250 | 9 | 72 | 0 | 0 |
| [simulated] Incident after start | off | 222 | 79 | 1 | 57 | 0 | 85 |
| [simulated] Incident after start | on | 222 | 79 | 1 | 57 | 0 | 85 |
| [simulated] No incident | off | 1051 | 642 | 24 | 385 | 0 | 0 |
| [simulated] No incident | on | 1051 | 642 | 24 | 385 | 0 | 0 |
## [simulated] TEST escalation-rule attribution

A record can trigger multiple fixed rules; per-rule counts may therefore overlap. Counts below are records on which `decide()` returned `escalate`.

| Fixed rule | Escalate actions attributed |
|---|---:|
| [simulated] Any rule | 85 |
| [simulated] Offline silence | 0 |
| [simulated] Delay beyond configured limit | 85 |
| [simulated] Safety reason | 0 |
| [simulated] Unknown child status at final stop | 0 |

## [simulated] Escalation artifact diagnosis

[simulated] Late incident points after start: 222; delay-rule escalations: 85; of those, 85 had a current-delay baseline already beyond window_end and 85 also met the configured p_late alert threshold. Visible-delay-only cases pre-empted by escalation (visible baseline late, but p_late below threshold): 0.
[simulated] Parent-alert recall on those points: 0.583; parent-notified recall including escalations: 0.983.
[simulated] The escalation/accounting hypothesis is supported: `decide()` returns `escalate` before alert rules, and the parent-alert metric excluded those actions.
[simulated] There were no visible-delay-only cases pre-empted here; where delay escalations had a visible-late baseline, the probability branch also met its alert threshold. Thus the recall gap is caused by excluding escalation from parent-alert accounting, not by a missing visible-delay-only action in this TEST slice.

Incident recalls split individual prediction points by prediction_time relative to that run's earliest incident start_ts; incident labels are evaluation-only and never model or Stage 3 inputs.

## [simulated] TEST p_late calibration (validation-selected pair)

| Predicted p_late bucket | Cases | Observed late rate |
|---|---:|---:|
| [simulated] 0.0-0.2 | 1577 | 0.081 |
| [simulated] 0.2-0.4 | 302 | 0.179 |
| [simulated] 0.4-0.6 | 110 | 0.445 |
| [simulated] 0.6-0.8 | 100 | 0.810 |
| [simulated] 0.8-1.0 | 1299 | 0.995 |

## [simulated] Limits

The simulator supplies no child boarding events, so the evaluator uses `waiting` for pickup and `on_bus` for drop-off; child-status-dependent branches are covered by decision tests.
Validation contains only 12 chronological days, so selected thresholds are noisy.
Incident-run Stage 2 P10-P90 coverage is **0.520** versus the 0.80 target; this is below target.
An incident before its start is not yet reflected in available features; the model cannot predict an unobserved incident from those inputs.
Incident labels and start_ts are evaluation-only and never passed as Stage 3 inputs.
