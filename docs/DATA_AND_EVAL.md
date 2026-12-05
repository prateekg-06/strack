# Data and Evaluation Spec

## StatusRecord (shared contract)
```python
@dataclass
class StatusRecord:
    bus_id: str
    stop_id: str
    mode: Literal["morning_pickup", "afternoon_dropoff"]
    ts: datetime                      # time this record was computed
    scheduled_arrival: datetime
    current_delay_s: int | None       # delay at the last Fresh ping
    offline_s: int | None             # now - last_ping_ts
    last_ping_ts: datetime | None
    location: tuple[float, float] | None
    data_state: Literal["fresh", "stale", "suspect", "offline"]
    signals: list[str]                # e.g. ["long_stop", "off_route", "jump"]
    eta_p10: datetime | None
    eta_p50: datetime | None
    eta_p90: datetime | None
    eta_source: Literal["model", "baseline", "none"]
    window_start: datetime
    window_end: datetime
    p_late: float | None
    child_status: Literal["waiting", "boarded", "on_bus", "dropped", "unknown"]
    action: Literal["none", "heads_up", "delay_alert", "status_unknown", "escalate"]
    next_update_ts: datetime | None
    reason_code: str | None           # traffic, long_stop, route_change, breakdown_suspected, safety, unknown
    reason_source: Literal["auto", "confirmed", "none"]
    message: str | None
```

All datetimes are timezone-aware UTC internally. Reject naive datetimes with a clear error and convert to
`Asia/Kolkata` only for display.

```python
@dataclass
class AlertHistory:
    # In-memory state keyed by bus_id + stop_id
    # stores action and timestamp entries
    ...

@dataclass
class ExternalContext:
    weather_code: int | None
    traffic_flag: bool
    human_note: str | None
    observed_segment_speed_kmh: float | None
    train_median_segment_speed_kmh: float | None
    recent_speeds_kmh: tuple[float, ...]  # ordered oldest to newest

@dataclass
class ParentContext:
    child_id: str
    stop_id: str
    language: Literal["en", "hi"]
```

## Ping schema
`bus_id, ts, lat, lon, speed_kmh, heading, accuracy_m`

## Data plan
1. **Simulation first** (`sim/simulator.py`): routes from OpenStreetMap/OSRM or hand-drawn polylines, stops, 60+ days, traffic by time of day, weather, random dwell times, signal dropouts, GPS noise and jumps.
2. **Independent delay injection:** inject incidents (breakdown, road closure, long stop) from a separate random process that is NOT a function of model features. This prevents circular evaluation.
3. **Real data (if possible):** 2 to 3 routes, a few weeks of pings. Keep separate from simulated data and report separately.
4. **Split by day, never by ping:** train / validation / test by date to avoid leakage.

## Baseline and timezone rules
- Split chronological train/validation/test boundaries are 60% / 20% / 20% of unique days, by date, with seed `42`.
- Baseline p50 = scheduled arrival + delay measured at the last Fresh ping.
- Baseline p10/p90 use empirical actual-minus-predicted error quantiles on train data only, bucketed by stops remaining.
- Stale ranges are baseline ranges widened in proportion to staleness.
- Suspect and Offline records have no ETA.
- Build `p_late` from a piecewise-linear CDF through `(eta_p10, 0.1)`, `(eta_p50, 0.5)`, and `(eta_p90, 0.9)`.
- Extrapolate linearly in both tails and clip CDF values to `[0, 1]`; set `p_late = 1 - CDF(window_end)`.
- On Fresh data, emit `delay_alert` when `scheduled_arrival + current_delay_s` is strictly later than `window_end`, regardless of `p_late`; cooldown and boarded suppression still apply.

## Metrics
| Stage | Metric | Target (hypothesis) |
|---|---|---|
| 1 | Precision/recall on injected faults not used to tune rules | recall >= 0.9 on stale/offline |
| 2 | MAE minutes vs baseline; p10-p90 coverage | beat baseline; coverage 0.75 to 0.85 |
| 3 | Alert precision, recall vs real/logged late arrivals; alerts per parent per week | precision >= 0.7; <= 3 alerts per parent per week |
| 4 | Incident-only precision/recall per cause; false named causes on no-incident points | report only |
| 5 | Number/time mismatches between message and record | 0 |

## Reporting rules
- Tag every result `[simulated]` or `[real]`.
- Always report the baseline next to the model.
- Report failures and limits in `eval/REPORT.md`.
- Select Stage 3 alert and heads-up thresholds on validation days only; never choose thresholds using TEST results.
