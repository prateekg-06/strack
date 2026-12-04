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


## Attributed Confusion Matrix

[simulated] Rows are expected states; columns use only the injected fault's detector (hit -> its target state, miss -> fresh). Clean observations retain Stage 1's actual output state.

| Expected / Predicted | fresh | stale | suspect | offline |
|---|---:|---:|---:|---:|
| [simulated] fresh | 2664 | 31 | 73 | 33 |
| [simulated] stale | 37 | 168 | 0 | 0 |
| [simulated] suspect | 86 | 0 | 306 | 0 |
| [simulated] offline | 40 | 0 | 0 | 162 |

## Raw End-to-End Confusion Matrix

[simulated] Rows are expected states; columns are Stage 1's actual returned data_state for every injected and clean observation.

| Expected / Predicted | fresh | stale | suspect | offline |
|---|---:|---:|---:|---:|
| [simulated] fresh | 2387 | 162 | 219 | 33 |
| [simulated] stale | 37 | 168 | 0 | 0 |
| [simulated] suspect | 56 | 0 | 336 | 0 |
| [simulated] offline | 0 | 40 | 0 | 162 |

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

## False-Negative and False-Positive Samples

[simulated] stale_gap FN: 10 sample(s) of 37 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 165.444s | 120.000s | 1.379 | none | fresh |
| [simulated] 148.916s | 120.000s | 1.241 | none | fresh |
| [simulated] 130.811s | 120.000s | 1.090 | none | fresh |
| [simulated] 120.779s | 120.000s | 1.006 | none | fresh |
| [simulated] 121.778s | 120.000s | 1.015 | none | fresh |
| [simulated] 123.179s | 120.000s | 1.026 | none | fresh |
| [simulated] 127.363s | 120.000s | 1.061 | none | fresh |
| [simulated] 122.540s | 120.000s | 1.021 | none | fresh |
| [simulated] 133.705s | 120.000s | 1.114 | long_stop | fresh |
| [simulated] 132.935s | 120.000s | 1.108 | none | fresh |

[simulated] stale_gap FP: 10 sample(s) of 31 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 93.900s | 120.000s | 0.783 | stale | stale |
| [simulated] 113.675s | 120.000s | 0.947 | stale | stale |
| [simulated] 65.700s | 120.000s | 0.548 | stale | stale |
| [simulated] 92.011s | 120.000s | 0.767 | stale | stale |
| [simulated] 108.247s | 120.000s | 0.902 | stale | stale |
| [simulated] 115.755s | 120.000s | 0.965 | stale | stale |
| [simulated] 117.166s | 120.000s | 0.976 | stale | stale |
| [simulated] 106.091s | 120.000s | 0.884 | stale | stale |
| [simulated] 57.412s | 120.000s | 0.478 | stale | stale |
| [simulated] 112.664s | 120.000s | 0.939 | stale | stale |

[simulated] jump FN: 10 sample(s) of 31 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 1572.740m | 1500.000m | 1.048 | off_route | suspect |
| [simulated] 1874.493m | 1500.000m | 1.250 | off_route | suspect |
| [simulated] 1630.641m | 1500.000m | 1.087 | off_route | suspect |
| [simulated] 1501.722m | 1500.000m | 1.001 | off_route | suspect |
| [simulated] 1546.865m | 1500.000m | 1.031 | off_route | suspect |
| [simulated] 1501.207m | 1500.000m | 1.001 | off_route | suspect |
| [simulated] 1578.778m | 1500.000m | 1.053 | off_route, long_stop | suspect |
| [simulated] 1607.605m | 1500.000m | 1.072 | off_route | suspect |
| [simulated] 1520.153m | 1500.000m | 1.013 | none | fresh |
| [simulated] 1600.161m | 1500.000m | 1.067 | off_route | suspect |

[simulated] jump FP: 10 sample(s) of 42 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 841.534m | 1500.000m | 0.561 | jump, off_route | suspect |
| [simulated] 1480.749m | 1500.000m | 0.987 | jump | suspect |
| [simulated] 1176.005m | 1500.000m | 0.784 | jump, off_route | suspect |
| [simulated] 1488.981m | 1500.000m | 0.993 | jump, off_route | suspect |
| [simulated] 1460.762m | 1500.000m | 0.974 | jump, off_route | suspect |
| [simulated] 1429.616m | 1500.000m | 0.953 | jump, off_route | suspect |
| [simulated] 1475.550m | 1500.000m | 0.984 | jump, off_route | suspect |
| [simulated] 1192.494m | 1500.000m | 0.795 | jump, off_route | suspect |
| [simulated] 1465.739m | 1500.000m | 0.977 | jump | suspect |
| [simulated] 1370.201m | 1500.000m | 0.913 | jump, off_route | suspect |

[simulated] off_route FN: 10 sample(s) of 55 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 168.710m | 150.000m | 1.125 | none | fresh |
| [simulated] 153.115m | 150.000m | 1.021 | none | fresh |
| [simulated] 171.109m | 150.000m | 1.141 | none | fresh |
| [simulated] 250.024m | 150.000m | 1.667 | none | fresh |
| [simulated] 155.241m | 150.000m | 1.035 | none | fresh |
| [simulated] 161.237m | 150.000m | 1.075 | none | fresh |
| [simulated] 171.391m | 150.000m | 1.143 | none | fresh |
| [simulated] 179.893m | 150.000m | 1.199 | none | fresh |
| [simulated] 152.593m | 150.000m | 1.017 | none | fresh |
| [simulated] 163.618m | 150.000m | 1.091 | none | fresh |

[simulated] off_route FP: 10 sample(s) of 28 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 148.399m | 150.000m | 0.989 | off_route | suspect |
| [simulated] 149.025m | 150.000m | 0.994 | off_route | suspect |
| [simulated] 124.735m | 150.000m | 0.832 | off_route | suspect |
| [simulated] 148.979m | 150.000m | 0.993 | off_route | suspect |
| [simulated] 125.807m | 150.000m | 0.839 | off_route | suspect |
| [simulated] 130.280m | 150.000m | 0.869 | off_route | suspect |
| [simulated] 132.685m | 150.000m | 0.885 | off_route | suspect |
| [simulated] 140.632m | 150.000m | 0.938 | off_route | suspect |
| [simulated] 138.173m | 150.000m | 0.921 | off_route | suspect |
| [simulated] 142.782m | 150.000m | 0.952 | off_route | suspect |

[simulated] offline FN: 10 sample(s) of 40 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 306.879s | 300.000s | 1.023 | stale | stale |
| [simulated] 328.151s | 300.000s | 1.094 | stale | stale |
| [simulated] 351.740s | 300.000s | 1.172 | stale | stale |
| [simulated] 302.119s | 300.000s | 1.007 | stale | stale |
| [simulated] 313.429s | 300.000s | 1.045 | stale | stale |
| [simulated] 322.832s | 300.000s | 1.076 | stale | stale |
| [simulated] 337.161s | 300.000s | 1.124 | stale | stale |
| [simulated] 433.489s | 300.000s | 1.445 | stale | stale |
| [simulated] 364.769s | 300.000s | 1.216 | stale | stale |
| [simulated] 339.184s | 300.000s | 1.131 | stale | stale |

[simulated] offline FP: 10 sample(s) of 33 total
| Injected magnitude | Configured threshold | Ratio | Signals | State |
|---:|---:|---:|---|---|
| [simulated] 291.437s | 300.000s | 0.971 | stale, offline | offline |
| [simulated] 292.533s | 300.000s | 0.975 | stale, offline | offline |
| [simulated] 270.994s | 300.000s | 0.903 | stale, offline | offline |
| [simulated] 289.519s | 300.000s | 0.965 | stale, offline | offline |
| [simulated] 239.112s | 300.000s | 0.797 | stale, offline | offline |
| [simulated] 284.526s | 300.000s | 0.948 | stale, offline | offline |
| [simulated] 288.823s | 300.000s | 0.963 | stale, offline | offline |
| [simulated] 283.645s | 300.000s | 0.945 | stale, offline | offline |
| [simulated] 243.301s | 300.000s | 0.811 | stale, offline | offline |
| [simulated] 295.592s | 300.000s | 0.985 | stale, offline | offline |

## Error Histogram by Ratio

[simulated] Buckets are half-open: <0.7, [0.7,0.9), [0.9,1.0), [1.0,1.1), [1.1,1.3), and >=1.3.

| Fault | Error | <0.7 | 0.7-0.9 | 0.9-1.0 | 1.0-1.1 | 1.1-1.3 | >=1.3 |
|---|---|---:|---:|---:|---:|---:|---:|
| [simulated] stale_gap | FN | 0 | 0 | 0 | 19 | 17 | 1 |
| [simulated] stale_gap | FP | 3 | 8 | 20 | 0 | 0 | 0 |
| [simulated] jump | FN | 0 | 0 | 0 | 25 | 4 | 2 |
| [simulated] jump | FP | 1 | 12 | 29 | 0 | 0 | 0 |
| [simulated] off_route | FN | 0 | 0 | 0 | 24 | 20 | 11 |
| [simulated] off_route | FP | 0 | 11 | 17 | 0 | 0 | 0 |
| [simulated] offline | FN | 0 | 0 | 0 | 20 | 14 | 6 |
| [simulated] offline | FP | 2 | 11 | 20 | 0 | 0 | 0 |

[simulated] Overall assessment: errors concentrate near ratio 1.0 (174/297 errors are in [0.9,1.1)); clear far-ratio suspected bugs: 20 FN >=1.3x and 6 FP <=0.7x. Ten-second ping spacing is relevant to time observations; injected clock skew is also shown in the traces. Location samples include both injected measurement noise and the simulator's GPS noise/jump behavior.

## Far-Ratio Error Traces

[simulated] Any FN >=1.3x or FP <=0.7x is treated as a suspected bug. The trace compares the exact Stage 1 rule measurements with configured thresholds.

### [simulated] stale_gap FN: magnitude=165.444s; threshold=120.000s; ratio=1.379; state=fresh; signals=none
[simulated] now=2025-02-27T01:42:25.444477+00:00; fault rule detected=False
[simulated] Rule trace: age=117.938s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=4.978m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_morning_pickup ts=2025-02-27T01:40:07.506441+00:00 lat=13.0468452 lon=77.6878350 speed=0.000km/h heading=0.000 accuracy=13.142m
[simulated] route_002_morning_pickup ts=2025-02-27T01:40:17.506441+00:00 lat=13.0468826 lon=77.6877899 speed=0.000km/h heading=0.000 accuracy=8.186m
[simulated] route_002_morning_pickup ts=2025-02-27T01:40:27.506441+00:00 lat=13.0469162 lon=77.6878203 speed=0.000km/h heading=0.000 accuracy=4.124m

### [simulated] stale_gap FP: magnitude=65.700s; threshold=120.000s; ratio=0.548; state=stale; signals=stale
[simulated] now=2025-02-25T09:11:15.700448+00:00; fault rule detected=True
[simulated] Rule trace: age=127.023s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=16.219m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_afternoon_dropoff ts=2025-02-25T09:08:58.677769+00:00 lat=13.0540253 lon=77.6912911 speed=0.000km/h heading=0.000 accuracy=8.069m
[simulated] route_002_afternoon_dropoff ts=2025-02-25T09:09:08.677769+00:00 lat=13.0541548 lon=77.6913600 speed=0.000km/h heading=0.000 accuracy=7.417m

### [simulated] stale_gap FP: magnitude=57.412s; threshold=120.000s; ratio=0.478; state=stale; signals=stale
[simulated] now=2025-02-23T09:11:47.412117+00:00; fault rule detected=True
[simulated] Rule trace: age=149.417s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=1.512m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_afternoon_dropoff ts=2025-02-23T09:08:57.994808+00:00 lat=13.0896405 lon=77.7813615 speed=0.000km/h heading=0.000 accuracy=10.806m
[simulated] route_003_afternoon_dropoff ts=2025-02-23T09:09:07.994808+00:00 lat=13.0896448 lon=77.7814090 speed=0.000km/h heading=0.000 accuracy=3.550m
[simulated] route_003_afternoon_dropoff ts=2025-02-23T09:09:17.994808+00:00 lat=13.0896539 lon=77.7813987 speed=0.000km/h heading=0.000 accuracy=11.653m

### [simulated] stale_gap FP: magnitude=56.594s; threshold=120.000s; ratio=0.472; state=stale; signals=stale
[simulated] now=2025-03-06T01:32:56.593829+00:00; fault rule detected=True
[simulated] Rule trace: age=127.341s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=18.420km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=47.051m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_morning_pickup ts=2025-03-06T01:30:39.252508+00:00 lat=13.0913210 lon=77.7555297 speed=18.420km/h heading=111.029 accuracy=14.092m
[simulated] route_003_morning_pickup ts=2025-03-06T01:30:49.252508+00:00 lat=13.0912671 lon=77.7559606 speed=18.420km/h heading=111.029 accuracy=14.032m

### [simulated] jump FN: magnitude=2021.093m; threshold=1500.000m; ratio=1.347; state=suspect; signals=off_route
[simulated] now=2025-03-01T01:54:11+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=18.374km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=1330.090m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=492.022m > 150.0m: True
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_morning_pickup ts=2025-03-01T01:54:00+00:00 lat=13.0978333 lon=77.8016885 speed=18.374km/h heading=69.513 accuracy=12.159m
[simulated] route_003_morning_pickup ts=2025-03-01T01:54:10+00:00 lat=13.1067233 lon=77.8099056 speed=18.374km/h heading=69.513 accuracy=8.070m

### [simulated] jump FN: magnitude=2002.383m; threshold=1500.000m; ratio=1.335; state=suspect; signals=off_route
[simulated] now=2025-03-04T01:47:41+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=15.940km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=1341.194m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=840.131m > 150.0m: True
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_morning_pickup ts=2025-03-04T01:47:30+00:00 lat=13.0595668 lon=77.6924304 speed=15.940km/h heading=11.186 accuracy=8.796m
[simulated] route_002_morning_pickup ts=2025-03-04T01:47:40+00:00 lat=13.0704710 lon=77.6871376 speed=15.940km/h heading=11.186 accuracy=11.106m

### [simulated] jump FP: magnitude=841.534m; threshold=1500.000m; ratio=0.561; state=suspect; signals=jump, off_route
[simulated] now=2025-02-25T01:33:31+00:00; fault rule detected=True
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=16.118km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=1657.216m > 1500.0m: True
[simulated] Rule trace: latest-to-route distance=288.976m > 150.0m: True
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_morning_pickup ts=2025-02-25T01:33:20+00:00 lat=13.0896422 lon=77.7599844 speed=16.118km/h heading=111.029 accuracy=9.685m
[simulated] route_003_morning_pickup ts=2025-02-25T01:33:30+00:00 lat=13.0911962 lon=77.7752023 speed=16.118km/h heading=111.029 accuracy=14.306m

### [simulated] off_route FN: magnitude=250.024m; threshold=150.000m; ratio=1.667; state=fresh; signals=none
[simulated] now=2025-02-26T01:41:31+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=241.444m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=138.662m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_morning_pickup ts=2025-02-26T01:40:30+00:00 lat=13.0469371 lon=77.6878061 speed=0.000km/h heading=0.000 accuracy=7.834m
[simulated] route_002_morning_pickup ts=2025-02-26T01:40:40+00:00 lat=13.0468864 lon=77.6877949 speed=0.000km/h heading=0.000 accuracy=5.138m
[simulated] route_002_morning_pickup ts=2025-02-26T01:40:50+00:00 lat=13.0468518 lon=77.6877827 speed=0.000km/h heading=0.000 accuracy=8.496m
[simulated] route_002_morning_pickup ts=2025-02-26T01:41:00+00:00 lat=13.0468727 lon=77.6877824 speed=0.000km/h heading=0.000 accuracy=10.299m
[simulated] route_002_morning_pickup ts=2025-02-26T01:41:10+00:00 lat=13.0468933 lon=77.6877380 speed=0.000km/h heading=0.000 accuracy=11.091m
[simulated] route_002_morning_pickup ts=2025-02-26T01:41:20+00:00 lat=13.0468600 lon=77.6877965 speed=0.000km/h heading=0.000 accuracy=3.409m
[simulated] route_002_morning_pickup ts=2025-02-26T01:41:30+00:00 lat=13.0479071 lon=77.6897492 speed=0.000km/h heading=0.000 accuracy=13.264m
[simulated] Injection note: measured distance to route was 138.7 m; required > 150.0 m

### [simulated] off_route FN: magnitude=241.620m; threshold=150.000m; ratio=1.611; state=fresh; signals=none
[simulated] now=2025-03-01T09:21:51+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=221.952m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=11.268m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_afternoon_dropoff ts=2025-03-01T09:21:30+00:00 lat=12.9847806 lon=77.6446213 speed=0.000km/h heading=0.000 accuracy=13.737m
[simulated] route_001_afternoon_dropoff ts=2025-03-01T09:21:40+00:00 lat=12.9848002 lon=77.6446102 speed=0.000km/h heading=0.000 accuracy=6.218m
[simulated] route_001_afternoon_dropoff ts=2025-03-01T09:21:50+00:00 lat=12.9846207 lon=77.6466503 speed=0.000km/h heading=0.000 accuracy=6.849m
[simulated] Injection note: measured distance to route was 11.3 m; required > 150.0 m

### [simulated] off_route FN: magnitude=229.714m; threshold=150.000m; ratio=1.531; state=fresh; signals=none
[simulated] now=2025-03-04T01:55:41+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=203.384m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=90.856m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-03-04T01:55:10+00:00 lat=12.9847499 lon=77.6445847 speed=0.000km/h heading=0.000 accuracy=9.119m
[simulated] route_001_morning_pickup ts=2025-03-04T01:55:20+00:00 lat=12.9847734 lon=77.6446086 speed=0.000km/h heading=0.000 accuracy=3.182m
[simulated] route_001_morning_pickup ts=2025-03-04T01:55:30+00:00 lat=12.9847567 lon=77.6445690 speed=0.000km/h heading=0.000 accuracy=6.337m
[simulated] route_001_morning_pickup ts=2025-03-04T01:55:40+00:00 lat=12.9835890 lon=77.6431242 speed=0.000km/h heading=0.000 accuracy=10.408m
[simulated] Injection note: measured distance to route was 90.9 m; required > 150.0 m

### [simulated] off_route FN: magnitude=242.006m; threshold=150.000m; ratio=1.613; state=fresh; signals=none
[simulated] now=2025-02-25T01:46:31+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=246.994m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=2.369m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-02-25T01:46:20+00:00 lat=12.9806594 lon=77.6267753 speed=0.000km/h heading=0.000 accuracy=9.152m
[simulated] route_001_morning_pickup ts=2025-02-25T01:46:30+00:00 lat=12.9805652 lon=77.6244978 speed=0.000km/h heading=0.000 accuracy=3.470m
[simulated] Injection note: measured distance to route was 2.4 m; required > 150.0 m

### [simulated] off_route FN: magnitude=213.777m; threshold=150.000m; ratio=1.425; state=fresh; signals=none
[simulated] now=2025-02-28T01:55:51+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=276.588m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=112.885m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-02-28T01:55:10+00:00 lat=12.9847819 lon=77.6446319 speed=0.000km/h heading=0.000 accuracy=6.900m
[simulated] route_001_morning_pickup ts=2025-02-28T01:55:20+00:00 lat=12.9847162 lon=77.6445423 speed=0.000km/h heading=0.000 accuracy=7.846m
[simulated] route_001_morning_pickup ts=2025-02-28T01:55:30+00:00 lat=12.9847601 lon=77.6446479 speed=0.000km/h heading=0.000 accuracy=4.276m
[simulated] route_001_morning_pickup ts=2025-02-28T01:55:40+00:00 lat=12.9847591 lon=77.6446127 speed=0.000km/h heading=0.000 accuracy=10.944m
[simulated] route_001_morning_pickup ts=2025-02-28T01:55:50+00:00 lat=12.9852691 lon=77.6421143 speed=0.000km/h heading=0.000 accuracy=5.543m
[simulated] Injection note: measured distance to route was 112.9 m; required > 150.0 m

### [simulated] off_route FN: magnitude=228.937m; threshold=150.000m; ratio=1.526; state=fresh; signals=none
[simulated] now=2025-03-04T09:19:51+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=22.397km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=209.628m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=138.290m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_afternoon_dropoff ts=2025-03-04T09:19:40+00:00 lat=12.9845861 lon=77.6440395 speed=22.397km/h heading=77.561 accuracy=14.453m
[simulated] route_001_afternoon_dropoff ts=2025-03-04T09:19:50+00:00 lat=12.9835421 lon=77.6456505 speed=22.397km/h heading=77.561 accuracy=10.841m
[simulated] Injection note: measured distance to route was 138.3 m; required > 150.0 m

### [simulated] off_route FN: magnitude=253.651m; threshold=150.000m; ratio=1.691; state=fresh; signals=none
[simulated] now=2025-02-26T01:39:01+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=237.960m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=88.180m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-02-26T01:38:40+00:00 lat=12.9779566 lon=77.6114483 speed=0.000km/h heading=0.000 accuracy=8.902m
[simulated] route_001_morning_pickup ts=2025-02-26T01:38:50+00:00 lat=12.9779525 lon=77.6114821 speed=0.000km/h heading=0.000 accuracy=9.029m
[simulated] route_001_morning_pickup ts=2025-02-26T01:39:00+00:00 lat=12.9768436 lon=77.6096037 speed=0.000km/h heading=0.000 accuracy=7.660m
[simulated] Injection note: measured distance to route was 88.2 m; required > 150.0 m

### [simulated] off_route FN: magnitude=233.460m; threshold=150.000m; ratio=1.556; state=fresh; signals=none
[simulated] now=2025-03-05T02:16:21+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=164.187m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=146.201m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_morning_pickup ts=2025-03-05T02:15:40+00:00 lat=13.1243928 lon=77.6908842 speed=0.000km/h heading=0.000 accuracy=12.964m
[simulated] route_002_morning_pickup ts=2025-03-05T02:15:50+00:00 lat=13.1244310 lon=77.6908538 speed=0.000km/h heading=0.000 accuracy=11.230m
[simulated] route_002_morning_pickup ts=2025-03-05T02:16:00+00:00 lat=13.1244663 lon=77.6908550 speed=0.000km/h heading=0.000 accuracy=14.719m
[simulated] route_002_morning_pickup ts=2025-03-05T02:16:10+00:00 lat=13.1244851 lon=77.6909384 speed=0.000km/h heading=0.000 accuracy=4.675m
[simulated] route_002_morning_pickup ts=2025-03-05T02:16:20+00:00 lat=13.1238782 lon=77.6895562 speed=0.000km/h heading=0.000 accuracy=5.338m
[simulated] Injection note: measured distance to route was 146.2 m; required > 150.0 m

### [simulated] off_route FN: magnitude=226.985m; threshold=150.000m; ratio=1.513; state=fresh; signals=none
[simulated] now=2025-03-04T01:52:11+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=222.745m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=109.192m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_morning_pickup ts=2025-03-04T01:52:00+00:00 lat=13.0690914 lon=77.6948377 speed=22.565km/h heading=14.110 accuracy=7.821m
[simulated] route_002_morning_pickup ts=2025-03-04T01:52:10+00:00 lat=13.0707034 lon=77.6960585 speed=0.000km/h heading=0.000 accuracy=9.443m
[simulated] Injection note: measured distance to route was 109.2 m; required > 150.0 m

### [simulated] off_route FN: magnitude=233.074m; threshold=150.000m; ratio=1.554; state=fresh; signals=none
[simulated] now=2025-02-27T09:08:21+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=258.827m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=89.130m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_afternoon_dropoff ts=2025-02-27T09:08:00+00:00 lat=13.0469111 lon=77.6877314 speed=0.000km/h heading=0.000 accuracy=8.194m
[simulated] route_002_afternoon_dropoff ts=2025-02-27T09:08:10+00:00 lat=13.0468878 lon=77.6877580 speed=0.000km/h heading=0.000 accuracy=5.168m
[simulated] route_002_afternoon_dropoff ts=2025-02-27T09:08:20+00:00 lat=13.0492019 lon=77.6880156 speed=0.000km/h heading=0.000 accuracy=3.329m
[simulated] Injection note: measured distance to route was 89.1 m; required > 150.0 m

### [simulated] off_route FN: magnitude=201.939m; threshold=150.000m; ratio=1.346; state=fresh; signals=none
[simulated] now=2025-03-02T09:06:31+00:00; fault rule detected=False
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=218.637m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=114.186m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_afternoon_dropoff ts=2025-03-02T09:05:50+00:00 lat=13.0875735 lon=77.7698947 speed=0.000km/h heading=0.000 accuracy=3.083m
[simulated] route_003_afternoon_dropoff ts=2025-03-02T09:06:00+00:00 lat=13.0875143 lon=77.7699091 speed=0.000km/h heading=0.000 accuracy=7.827m
[simulated] route_003_afternoon_dropoff ts=2025-03-02T09:06:10+00:00 lat=13.0876176 lon=77.7698969 speed=0.000km/h heading=0.000 accuracy=7.356m
[simulated] route_003_afternoon_dropoff ts=2025-03-02T09:06:20+00:00 lat=13.0875796 lon=77.7698659 speed=0.000km/h heading=0.000 accuracy=7.801m
[simulated] route_003_afternoon_dropoff ts=2025-03-02T09:06:30+00:00 lat=13.0888917 lon=77.7713693 speed=0.000km/h heading=0.000 accuracy=10.588m
[simulated] Injection note: measured distance to route was 114.2 m; required > 150.0 m

### [simulated] offline FN: magnitude=433.489s; threshold=300.000s; ratio=1.445; state=stale; signals=stale
[simulated] now=2025-02-23T09:45:03.489041+00:00; fault rule detected=False
[simulated] Rule trace: age=289.847s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=7.828m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:39:23.642048+00:00 lat=13.1244856 lon=77.6909362 speed=0.000km/h heading=0.000 accuracy=6.098m
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:39:33.642048+00:00 lat=13.1244458 lon=77.6908805 speed=0.000km/h heading=0.000 accuracy=5.002m
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:39:43.642048+00:00 lat=13.1245245 lon=77.6909245 speed=0.000km/h heading=0.000 accuracy=10.774m
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:39:53.642048+00:00 lat=13.1244955 lon=77.6908673 speed=0.000km/h heading=0.000 accuracy=9.641m
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:40:03.642048+00:00 lat=13.1244340 lon=77.6909205 speed=0.000km/h heading=0.000 accuracy=7.476m
[simulated] route_002_afternoon_dropoff ts=2025-02-23T09:40:13.642048+00:00 lat=13.1244860 lon=77.6908718 speed=0.000km/h heading=0.000 accuracy=13.139m

### [simulated] offline FN: magnitude=454.131s; threshold=300.000s; ratio=1.514; state=stale; signals=stale
[simulated] now=2025-02-28T02:00:14.131109+00:00; fault rule detected=False
[simulated] Rule trace: age=231.109s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=17.420km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=54.974m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-02-28T01:56:13.021822+00:00 lat=12.9833381 lon=77.6380420 speed=17.420km/h heading=77.561 accuracy=9.400m
[simulated] route_001_morning_pickup ts=2025-02-28T01:56:23.021822+00:00 lat=12.9834555 lon=77.6385349 speed=17.420km/h heading=77.561 accuracy=12.278m

### [simulated] offline FN: magnitude=396.364s; threshold=300.000s; ratio=1.321; state=stale; signals=stale
[simulated] now=2025-03-04T09:26:06.364377+00:00; fault rule detected=False
[simulated] Rule trace: age=259.843s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=20.999km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=57.704m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_afternoon_dropoff ts=2025-03-04T09:21:36.520948+00:00 lat=13.0972075 lon=77.8000094 speed=20.999km/h heading=69.513 accuracy=14.695m
[simulated] route_003_afternoon_dropoff ts=2025-03-04T09:21:46.520948+00:00 lat=13.0973614 lon=77.8005182 speed=20.999km/h heading=69.513 accuracy=5.699m

### [simulated] offline FN: magnitude=444.102s; threshold=300.000s; ratio=1.480; state=stale; signals=stale
[simulated] now=2025-03-03T09:31:14.101837+00:00; fault rule detected=False
[simulated] Rule trace: age=222.774s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=12.023m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:26:21.328257+00:00 lat=12.9846098 lon=77.6509491 speed=0.000km/h heading=0.000 accuracy=9.891m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:26:31.328257+00:00 lat=12.9847362 lon=77.6510113 speed=0.000km/h heading=0.000 accuracy=7.609m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:26:41.328257+00:00 lat=12.9847015 lon=77.6509733 speed=0.000km/h heading=0.000 accuracy=7.850m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:26:51.328257+00:00 lat=12.9847323 lon=77.6510193 speed=0.000km/h heading=0.000 accuracy=7.971m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:27:01.328257+00:00 lat=12.9847197 lon=77.6509849 speed=0.000km/h heading=0.000 accuracy=7.836m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:27:11.328257+00:00 lat=12.9847085 lon=77.6509478 speed=0.000km/h heading=0.000 accuracy=14.286m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:27:21.328257+00:00 lat=12.9846667 lon=77.6510002 speed=0.000km/h heading=0.000 accuracy=7.029m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:27:31.328257+00:00 lat=12.9847708 lon=77.6510303 speed=0.000km/h heading=0.000 accuracy=14.138m

### [simulated] offline FN: magnitude=395.357s; threshold=300.000s; ratio=1.318; state=stale; signals=stale
[simulated] now=2025-02-26T09:36:25.357450+00:00; fault rule detected=False
[simulated] Rule trace: age=272.016s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=23.700km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=67.486m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_afternoon_dropoff ts=2025-02-26T09:31:43.341740+00:00 lat=13.1041350 lon=77.6913446 speed=23.700km/h heading=355.873 accuracy=12.679m
[simulated] route_002_afternoon_dropoff ts=2025-02-26T09:31:53.341740+00:00 lat=13.1047361 lon=77.6912582 speed=23.700km/h heading=355.873 accuracy=9.687m

### [simulated] offline FN: magnitude=434.293s; threshold=300.000s; ratio=1.448; state=stale; signals=stale
[simulated] now=2025-03-06T09:11:14.293282+00:00; fault rule detected=False
[simulated] Rule trace: age=288.733s; stale if >= 120s: True; offline if >= 300s: False
[simulated] Rule trace: speed=22.755km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=53.092m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_003_afternoon_dropoff ts=2025-03-06T09:06:15.560465+00:00 lat=13.0883779 lon=77.7633411 speed=22.755km/h heading=111.029 accuracy=10.683m
[simulated] route_003_afternoon_dropoff ts=2025-03-06T09:06:25.560465+00:00 lat=13.0881633 lon=77.7637790 speed=22.755km/h heading=111.029 accuracy=13.302m

### [simulated] offline FP: magnitude=170.650s; threshold=300.000s; ratio=0.569; state=offline; signals=stale, offline
[simulated] now=2025-03-04T09:41:50.650285+00:00; fault rule detected=True
[simulated] Rule trace: age=312.464s; stale if >= 120s: True; offline if >= 300s: True
[simulated] Rule trace: speed=28.528km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=86.666m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_002_afternoon_dropoff ts=2025-03-04T09:36:28.186655+00:00 lat=13.1273044 lon=77.6910996 speed=28.528km/h heading=3.526 accuracy=4.042m
[simulated] route_002_afternoon_dropoff ts=2025-03-04T09:36:38.186655+00:00 lat=13.1280787 lon=77.6911908 speed=28.528km/h heading=3.526 accuracy=14.667m

### [simulated] offline FP: magnitude=146.384s; threshold=300.000s; ratio=0.488; state=offline; signals=stale, offline
[simulated] now=2025-03-03T01:46:36.383677+00:00; fault rule detected=True
[simulated] Rule trace: age=353.657s; stale if >= 120s: True; offline if >= 300s: True
[simulated] Rule trace: speed=17.458km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=44.188m > 1500.0m: False
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-03-03T01:40:32.726463+00:00 lat=12.9805307 lon=77.6228156 speed=17.458km/h heading=87.473 accuracy=9.003m
[simulated] route_001_morning_pickup ts=2025-03-03T01:40:42.726463+00:00 lat=12.9804934 lon=77.6232216 speed=17.458km/h heading=87.473 accuracy=5.011m


## Raw Versus Attributed Differences

[simulated] The attributed matrix records only the injected fault's detector (hit -> its target state, miss -> fresh). The raw matrix uses the complete Stage 1 state, so unrelated speed, jump, off-route, stale, or offline rules can move cases into another state.

| Fault | Cases where raw state differs from attributed state | Rule/signal causes among differences |
|---|---:|---|
| [simulated] stale_gap | 0 | none |
| [simulated] jump | 176 | long_stop=10, off_route=176 |
| [simulated] off_route | 0 | none |
| [simulated] offline | 171 | long_stop=1, stale=171 |

## Clean Suspect Observations

[simulated] Clean suspect 1: state=suspect; signals=jump; explanation: consistent with a simulator-native GPS jump: the jump rule fired. The simulator does not tag the originating ping, so this is evidence of consistency rather than a definitive provenance label.
[simulated] now=2025-03-03T09:03:51+00:00
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=23.678km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=3369.153m > 1500.0m: True
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:03:40+00:00 lat=13.0026146 lon=77.5892146 speed=23.678km/h heading=64.157 accuracy=6.963m
[simulated] route_001_afternoon_dropoff ts=2025-03-03T09:03:50+00:00 lat=12.9765118 lon=77.6050039 speed=23.678km/h heading=64.157 accuracy=3.743m

[simulated] Clean suspect 2: state=suspect; signals=jump; explanation: consistent with a simulator-native GPS jump: the jump rule fired. The simulator does not tag the originating ping, so this is evidence of consistency rather than a definitive provenance label.
[simulated] now=2025-03-06T01:35:51+00:00
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=0.000km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=2160.752m > 1500.0m: True
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-03-06T01:35:40+00:00 lat=12.9767541 lon=77.6055561 speed=0.000km/h heading=0.000 accuracy=5.047m
[simulated] route_001_morning_pickup ts=2025-03-06T01:35:50+00:00 lat=12.9751076 lon=77.6254257 speed=0.000km/h heading=0.000 accuracy=12.254m

[simulated] Clean suspect 3: state=suspect; signals=jump; explanation: consistent with a simulator-native GPS jump: the jump rule fired. The simulator does not tag the originating ping, so this is evidence of consistency rather than a definitive provenance label.
[simulated] now=2025-02-23T01:44:11+00:00
[simulated] Rule trace: age=1.000s; stale if >= 120s: False; offline if >= 300s: False
[simulated] Rule trace: speed=15.871km/h > 90.0km/h: False (sets suspect without adding a signal)
[simulated] Rule trace: previous-to-latest distance=1848.059m > 1500.0m: True
[simulated] Rule trace: latest-to-route distance=0.000m > 150.0m: False
[simulated] Rule trace: long_stop signal: False
[simulated] Exact rule-relevant pings:
[simulated] route_001_morning_pickup ts=2025-02-23T01:34:30+00:00 lat=12.9763542 lon=77.6046526 speed=18.942km/h heading=64.157 accuracy=7.034m
[simulated] route_001_morning_pickup ts=2025-02-23T01:44:10+00:00 lat=12.9804103 lon=77.6211926 speed=15.871km/h heading=87.473 accuracy=12.187m


## Limitations

- [simulated] All pings, routes, native simulator dropouts/jumps, and injected fault cases are synthetic and generated from the same simulator; these results do not establish real-world performance.
- [simulated] Route geometry is approximated by the run's un-injected GPS track because the simulator does not export a separate route table.
- [simulated] Boundary jitter is synthetic. Counts are repeated randomized scenarios over a limited set of test-day runs, so Wilson intervals do not account for all dependence between cases.
- [simulated] Added measurement noise is deliberately a stress perturbation and is not calibrated to a real device's GPS or clock error distribution.
- [simulated] Labels derive from the same thresholds the code uses, so this checks implementation against the spec, not whether the thresholds are right.
- Thresholds were taken as configured and were not tuned using these test results.
