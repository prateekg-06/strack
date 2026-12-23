# Stage 4 Explanation Evaluation

[simulated] Rules and mappings were not tuned on TEST. Segment medians use TRAIN-day moving pings only.

[simulated] Chronological split: 36 TRAIN days, 12 TEST days; 1443 sampled prediction points.
[simulated] A prediction point is sampled every configured `stage1.stale_after_s` during each TEST run. Only pings available at or before that point are passed to Stage 1 and Stage 4. Incident intervals are joined after prediction for evaluation labels only.
[simulated] Label mapping for the Stage 4 reason taxonomy: `long_stop` -> `long_stop`, `road_closure` -> `traffic`, `breakdown` -> `breakdown_suspected`, and no active incident -> `unknown`.
[simulated] The simulator has no independent traffic-flag series; the evaluation passes `traffic_flag=False`. It treats nonzero `weather_code` as a weather flag and code 0 as clear.

## [simulated] TEST incident-only cause metrics

[simulated] `unknown` output: 1380/1443 (0.956).
[simulated] `unknown` among active-incident samples: 90/90 (1.000).

[simulated] Precision and recall below use incident-labeled TEST points only. Predictions on no-incident points are excluded from these cause metrics.

| [simulated] Cause | Incident TP | Incident predictions | Incident support | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| [simulated] long_stop | 0 | 0 | 27 | n/a | 0.0% |
| [simulated] route_change | 0 | 0 | 0 | n/a | n/a |
| [simulated] traffic | 0 | 0 | 26 | n/a | 0.0% |
| [simulated] breakdown_suspected | 0 | 0 | 37 | n/a | 0.0% |
| [simulated] safety | 0 | 0 | 0 | n/a | n/a |

## [simulated] TEST false named causes on no-incident points

[simulated] Each rate is the count of that auto/confirmed reason among no-incident points divided by all no-incident points.

| [simulated] Cause | No-incident named outputs | No-incident points | False-named-cause rate |
|---|---:|---:|---:|
| [simulated] long_stop | 0 | 1353 | 0.0% |
| [simulated] route_change | 2 | 1353 | 0.1% |
| [simulated] traffic | 60 | 1353 | 4.4% |
| [simulated] breakdown_suspected | 1 | 1353 | 0.1% |
| [simulated] safety | 0 | 1353 | 0.0% |

[simulated] No-incident points where Stage 4 would name a cause without the parent-facing confirmation rule: 63/1353 (4.7%).
[simulated] No-incident points where a cause is nameable with the confirmation rule (`reason_source == confirmed`): 0/1353 (0.0%). This evaluation supplies no human confirmation notes.
[simulated] `unknown` on a no-incident point is the correct output; it is not counted as an incident-cause match.


## [simulated] TEST confusion matrix

Rows are incident labels active at the prediction point; columns are Stage 4 `reason_code` outputs.

| [simulated] Actual \ Predicted | long_stop | route_change | traffic | breakdown_suspected | safety | unknown |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] long_stop | 0 | 0 | 0 | 0 | 0 | 27 |
| [simulated] road_closure | 0 | 0 | 0 | 0 | 0 | 26 |
| [simulated] breakdown | 0 | 0 | 0 | 0 | 0 | 37 |
| [simulated] no_incident | 0 | 2 | 60 | 1 | 0 | 1290 |

## [simulated] Limits

The simulator creates `long_stop`, `road_closure`, and `breakdown` events as stationary waits at a stop and emits GPS pings throughout those events. Stage 1's `long_stop` signal is specifically for stationary locations away from stops, and the simulator supplies no breakdown-specific telemetry. Stage 4 does not identify incident types on this simulator. The traffic rule fires on 4.4% of no-incident points, so parent-facing causes require human confirmation.
Weather-code semantics are not documented beyond category values; treating nonzero codes as a weather flag is an evaluation assumption. No traffic flag is synthesized from incident labels or simulator traffic internals.

