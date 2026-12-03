# Stage 1 Evaluation

[simulated] Evaluation uses 60 simulated days; only the chronological final 20% is scored.
[simulated] Seed: `42`. Test dates: `2025-02-23` through `2025-03-06` (12 days).
[simulated] Each fault type has 400 cases; labels use actual injected magnitude relative to the configured threshold (positive at >= 1.0x).
[simulated] Magnitudes are 1.5x, 1.1x, 0.9x, and 0.5x the configured threshold; each receives independent +/-15% jitter.
[simulated] Injected locations also receive independent Gaussian measurement noise (20% of the relevant distance threshold); stale/offline trials receive Gaussian clock skew (25% of the time threshold).

## Fault detection

| Fault | TP | FP | FN | TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) | Recall >=1.3x | False alarm <=0.7x |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [simulated] stale_gap | 168 | 31 | 37 | 164 | 0.844 (0.787-0.888) | 0.820 (0.761-0.866) | 0.989 (88/89) | 0.030 (3/100) |
| [simulated] jump | 163 | 42 | 31 | 164 | 0.795 (0.735-0.845) | 0.840 (0.782-0.885) | 0.979 (93/95) | 0.010 (1/100) |
| [simulated] off_route | 143 | 28 | 55 | 174 | 0.836 (0.774-0.884) | 0.722 (0.656-0.780) | 0.883 (83/94) | 0.000 (0/100) |
| [simulated] offline | 162 | 33 | 40 | 165 | 0.831 (0.772-0.877) | 0.802 (0.742-0.851) | 0.938 (91/97) | 0.020 (2/100) |

[simulated] Clearly-above recall uses actual ratios >= 1.3x; clearly-below false-alarm rate uses actual ratios <= 0.7x.

## Un-injected clean-data false alarms

[simulated] 2000 randomized observations from test-day simulator pings; all are treated as expected fresh because the evaluation adds no fault.

| Predicted state on clean observations | Count | Rate of clean observations |
|---|---:|---:|
| [simulated] fresh | 1997 | 0.999 (1997/2000) |
| [simulated] stale | 0 | 0.000 (0/2000) |
| [simulated] suspect | 3 | 0.002 (3/2000) |
| [simulated] offline | 0 | 0.000 (0/2000) |

## Data-state confusion matrix

[simulated] Rows are expected states; columns are detector-attributed states. For injected cases, each case's fault-specific detector maps a hit to that fault's state and a miss to fresh; this makes the matrix reconcile exactly with per-type counts. Clean observations retain Stage 1's actual output state.

| Expected / Predicted | fresh | stale | suspect | offline |
|---|---:|---:|---:|---:|
| [simulated] fresh | 2664 | 31 | 73 | 33 |
| [simulated] stale | 37 | 168 | 0 | 0 |
| [simulated] suspect | 86 | 0 | 306 | 0 |
| [simulated] offline | 40 | 0 | 0 | 162 |

## Off-route false-negative samples

| Actual magnitude / threshold | Reason not detected |
|---:|---|
| 1.125x | measured distance to route was 119.2 m; required > 150.0 m |
| 1.021x | measured distance to route was 121.9 m; required > 150.0 m |
| 1.141x | measured distance to route was 109.0 m; required > 150.0 m |
| 1.667x | measured distance to route was 138.7 m; required > 150.0 m |
| 1.035x | measured distance to route was 138.4 m; required > 150.0 m |
| 1.075x | measured distance to route was 131.3 m; required > 150.0 m |
| 1.143x | measured distance to route was 146.9 m; required > 150.0 m |
| 1.199x | measured distance to route was 57.9 m; required > 150.0 m |
| 1.017x | measured distance to route was 134.7 m; required > 150.0 m |
| 1.091x | measured distance to route was 19.9 m; required > 150.0 m |

## Limitations

- [simulated] All pings, routes, native simulator dropouts/jumps, and injected fault cases are synthetic and generated from the same simulator; these results do not establish real-world performance.
- [simulated] Route geometry is approximated by the run's un-injected GPS track because the simulator does not export a separate route table.
- [simulated] Boundary jitter is synthetic. Counts are repeated randomized scenarios over a limited set of test-day runs, so Wilson intervals do not account for all dependence between cases.
- [simulated] Added measurement noise is deliberately a stress perturbation and is not calibrated to a real device's GPS or clock error distribution.
- [simulated] Labels derive from the same thresholds the code uses, so this checks implementation against the spec, not whether the thresholds are right.
- Thresholds were taken as configured and were not tuned using these test results.
