# Stage 1 Evaluation

[simulated] Evaluation uses 60 simulated days; only the chronological final 20% is scored.
[simulated] Seed: `42`. Test dates: `2025-02-23` through `2025-03-06` (12 days).
[simulated] Each fault type has 400 cases: 200 nominal positives and 200 nominal negatives.
[simulated] Magnitudes are 1.5x, 1.1x, 0.9x, and 0.5x the configured threshold; each receives independent +/-15% jitter. Labels use the nominal magnitude, so below-threshold cases remain negatives.

## Fault detection

| Fault | TP | FP | FN | TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) |
|---|---:|---:|---:|---:|---:|---:|
| [simulated] stale_gap | 177 | 11 | 23 | 189 | 0.941 (0.898-0.967) | 0.885 (0.833-0.922) |
| [simulated] jump | 177 | 14 | 23 | 186 | 0.927 (0.881-0.956) | 0.885 (0.833-0.922) |
| [simulated] off_route | 151 | 13 | 49 | 187 | 0.921 (0.869-0.953) | 0.755 (0.691-0.809) |
| [simulated] offline | 177 | 15 | 23 | 185 | 0.922 (0.875-0.952) | 0.885 (0.833-0.922) |

## Un-injected clean-data false alarms

[simulated] 2000 randomized observations from test-day simulator pings; all are treated as expected fresh because the evaluation adds no fault.

| Predicted state on clean observations | Count | Rate of clean observations |
|---|---:|---:|
| [simulated] fresh | 2000 | 1.000 (2000/2000) |
| [simulated] stale | 0 | 0.000 (0/2000) |
| [simulated] suspect | 0 | 0.000 (0/2000) |
| [simulated] offline | 0 | 0.000 (0/2000) |

## Data-state confusion matrix

[simulated] Rows are expected states; columns are Stage 1 output states. The matrix combines randomized injected/control cases and clean observations.

| Expected / Predicted | fresh | stale | suspect | offline |
|---|---:|---:|---:|---:|
| [simulated] fresh | 2386 | 196 | 203 | 15 |
| [simulated] stale | 23 | 177 | 0 | 0 |
| [simulated] suspect | 52 | 0 | 348 | 0 |
| [simulated] offline | 0 | 23 | 0 | 177 |

## Limitations

- [simulated] All pings, routes, native simulator dropouts/jumps, and injected fault cases are synthetic and generated from the same simulator; these results do not establish real-world performance.
- [simulated] Route geometry is approximated by the run's un-injected GPS track because the simulator does not export a separate route table.
- [simulated] Boundary jitter is synthetic. Counts are repeated randomized scenarios over a limited set of test-day runs, so Wilson intervals do not account for all dependence between cases.
- Thresholds were taken as configured and were not tuned using these test results.
