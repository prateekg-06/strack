# Stage 4 Explanation Evaluation

[simulated] Rules and mappings were not tuned on TEST. Segment medians use TRAIN-day moving pings only.

[simulated] Chronological split: 36 TRAIN days, 12 TEST days; 1443 sampled prediction points.
[simulated] A prediction point is sampled every configured `stage1.stale_after_s` during each TEST run. Only pings available at or before that point are passed to Stage 1 and Stage 4. Incident intervals are joined after prediction for evaluation labels only.
[simulated] Label mapping for the Stage 4 reason taxonomy: `long_stop` -> `long_stop`, `road_closure` -> `traffic`, `breakdown` -> `breakdown_suspected`, and no active incident -> `unknown`.
[simulated] The simulator has no independent traffic-flag series; the evaluation passes `traffic_flag=False`. It treats nonzero `weather_code` as a weather flag and code 0 as clear.

## [simulated] TEST summary

[simulated] Accuracy against the stated label mapping: 964/1443 (0.668).
[simulated] `unknown` output: 1012/1443 (0.701).
[simulated] `unknown` among active-incident samples: 65/90 (0.722).

| [simulated] Actual label | Samples | Target | Matches | Accuracy | Unknown |
|---|---:|---|---:|---:|---:|
| [simulated] long_stop | 27 | long_stop | 0 | 0.000 | 24 |
| [simulated] road_closure | 26 | traffic | 17 | 0.654 | 9 |
| [simulated] breakdown | 37 | breakdown_suspected | 0 | 0.000 | 32 |
| [simulated] none | 1353 | unknown | 947 | 0.700 | 947 |

## [simulated] TEST confusion matrix

Rows are incident labels active at the prediction point; columns are Stage 4 `reason_code` outputs.

| [simulated] Actual \ Predicted | long_stop | route_change | traffic | breakdown_suspected | unknown |
|---|---:|---:|---:|---:|---:|
| [simulated] long_stop | 0 | 0 | 3 | 0 | 24 |
| [simulated] road_closure | 0 | 0 | 17 | 0 | 9 |
| [simulated] breakdown | 0 | 0 | 5 | 0 | 32 |
| [simulated] no_incident | 0 | 2 | 403 | 1 | 947 |

## [simulated] Limits

The simulator creates `long_stop`, `road_closure`, and `breakdown` events as stationary waits at a stop and emits GPS pings throughout those events. Stage 1's `long_stop` signal is specifically for stationary locations away from stops, and the simulator supplies no breakdown-specific telemetry. Therefore the observed signals and recent speeds do not reliably distinguish these incident types; per-type accuracy is only the measured result above, not evidence of general incident identification.
Weather-code semantics are not documented beyond category values; treating nonzero codes as a weather flag is an evaluation assumption. No traffic flag is synthesized from incident labels or simulator traffic internals.

