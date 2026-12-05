# Bug v2 Architecture

All stages read and write one shared **StatusRecord** per (bus_id, stop_id). Stages are chained, but Stage 4 also reads Stage 1 signals directly and Stage 3 reads child status from BTrack. Alert history is external state in `AlertHistory`; `ParentContext` and `ExternalContext` are separate inputs and are not added to `StatusRecord`.

```mermaid
flowchart TD
    GPS[GPS pings + route + stops] --> S1[Stage 1 Trust]
    S1 -->|Fresh location + state| S2[Stage 2 Predict]
    S1 -->|signals: long stop, off-route, offline| S4[Stage 4 Explain]
    S2 -->|ETA p10/p50/p90 or no ETA| S3[Stage 3 Decide]
    CHILD[Child boarding status from BTrack] --> S3
    MODE[Morning/afternoon mode + pickup window] --> S3
    S3 -->|action + next update time| S4
    HUMAN[Attendant / dispatcher note] --> S4
    S4 -->|reason + source| S5[Stage 5 Communicate]
    S3 --> S5
    S5 --> VER{Verifier: numbers match record?}
    VER -->|yes| OUT[Parent message]
    VER -->|no| TPL[Fallback to plain template]
    TPL --> OUT
    S3 -->|escalate rule hit| DISP[Dispatcher queue]
```

## Stage table
| Stage | Input | Process | Output | Key constraint |
|---|---|---|---|---|
| 1 Trust | GPS pings, route, stops | Rules: stale, jump, off-route, long stop, no pings | Location + state: Fresh / Stale / Suspect / Offline | Offline means unknown, never late |
| 2 Predict | Fresh/Stale/Suspect/Offline state, last Fresh ping, scheduled arrival, current delay, weather, speed, stops left, segment history | Baseline vs LightGBM quantile (p10/p50/p90) | ETA range per stop | Fresh: model or baseline. Stale: widened baseline. Suspect/Offline: no ETA |
| 3 Decide | ETA range, pickup window, child status, mode, alert history | Piecewise-linear CDF to calculate p_late; visible-delay rule; fixed thresholds + cooldown | none / heads_up / delay_alert / status_unknown / escalate + next update time | Fresh current-delay baseline beyond window alerts directly. No pickup delay alert if child already boarded |
| 4 Explain | Stage 1 signals, observed speed, TRAIN segment median, weather/traffic, human note | Rules suggest a cause; unsupported or safety-suspected causes stay "checking" until confirmed | Reason + source (auto / confirmed) | Never require input from a moving driver. Safety causes go to a person |
| 5 Communicate | StatusRecord, ParentContext (child_id, stop_id, language) | English/Hindi templates for alerts; LLM only for Q&A and wording | Message | Verifier checks times, numbers, and confirmed causes. Mismatch means template |

## What each stage fixes that the previous cannot
- Trust: raw GPS cannot be believed.
- Predict: a clean location is not an arrival time.
- Decide: a changing ETA is noise without a rule and child context.
- Explain: an alert without a cause leaves parents anxious.
- Communicate: codes and numbers are not readable by parents.

## Failure behavior
| If this breaks | Parent sees |
|---|---|
| Stage 1 returns Offline | "We lost the bus signal, checking now" |
| Stage 2 fails or lacks sufficient history | Scheduled time plus last known Fresh delay |
| Stage 1 returns Stale | Baseline ETA range with "last updated X min ago"; heads_up only |
| Stage 1 returns Suspect | "Status unknown" and no ETA |
| Stage 4 gets no confirmation | "Cause being checked" |
| Stage 5 verifier fails | Plain template message |

`bug.pipeline.run` wraps each stage: Stage 1 failures are treated as Offline;
Stage 2 failures use the current-delay baseline; Stage 3 failures suppress ETA
and report status unknown; Stage 4 failures leave the cause unconfirmed; and
Stage 5 verification/render failures use localized plain wording. A Stage 2
model and its feature/history artifacts are optional runtime inputs and must be
trained on TRAIN days only. Without a fitted model, configured Stage 2 falls
back to baseline.

## Parent-facing message rules
- Display times in Asia/Kolkata. Delay minutes come from the Stage 2 p50 relative to
  `scheduled_arrival`, or from `current_delay_s` when p50 is unavailable; stale age comes
  from `offline_s` (or `ts - last_ping_ts`).
- Stale delay and escalation templates describe the estimate as being from the last update
  and include its age; they never present that delay as current.
- Parent-facing messages name a reason only when `reason_source == "confirmed"`.
  Every rule-derived (`auto`) reason remains on the record for dispatcher/evaluation use,
  while the parent sees "We're checking the cause" (or the Hindi equivalent).
- An escalation still alerts the transport office for configured safety reasons, but its
  parent-facing message names a cause only when that cause is confirmed.
- Offline and Suspect messages describe status uncertainty, never lateness. An Offline
  escalation may say the transport office was alerted, but must not claim the bus is late,
  delayed, or on time.
- Any generated message with a time or number that does not match the record, or a cause
  not confirmed on the record, falls back to the localized plain template.

## Status and time contracts
- All `datetime` values in `StatusRecord` are timezone-aware UTC internally. Naive datetimes are rejected.
- Display datetimes in `Asia/Kolkata`; do not change stored values.
- `scheduled_arrival` is the route stop scheduled arrival.
- `current_delay_s` is the delay measured at the last Fresh ping.
- `offline_s` is `now - last_ping_ts`; it is `None` while there is no usable elapsed-since-ping value.
- Offline begins at 300 seconds of silence. Escalation at 600 seconds is measured from `last_ping_ts`, not as 600 seconds after entering Offline state.
- A Fresh ping resets `offline_s`; it is included in `StatusRecord` for Stage 3 escalation.

## Baseline and data-state behavior
- Baseline p50 is `scheduled_arrival + current_delay_s`.
- Baseline p10/p90 come from empirical actual-minus-predicted error quantiles from the train split, bucketed by stops remaining.
- Fresh data uses the LightGBM model when enabled and history is sufficient; otherwise it uses baseline.
- Stale data uses the baseline only, widened in proportion to staleness, and Stage 3 may emit `heads_up` only.
- Stale wording must include "last updated X min ago".
- Suspect data emits no ETA and Stage 3 emits `status_unknown`.
- Offline emits no ETA and Stage 3 emits `status_unknown`.
- The route producer marks the destination record with the `final_stop` signal;
  Stage 3 uses it with `child_status == "unknown"` for the final-stop escalation rule.

## Mode logic (Stage 3)
- **Morning pickup:** parent waits at the stop. Alert on delay beyond the pickup window. Suppress if child status is `boarded`.
- **Afternoon drop-off:** parent times their arrival. Alert when ETA to the drop stop shifts materially. Include child status `on_bus` / `dropped`.
- For Fresh data, emit a delay alert when `scheduled_arrival + current_delay_s` is later than `window_end`, regardless of `p_late`; cooldown and boarded suppression still apply.

## Escalation rules (fixed, not learned)
Escalate to dispatcher when any holds: Offline silence longer than `escalate_offline_s`; delay beyond `escalate_delay_min`; reason class is `safety` or `breakdown_suspected`; child expected `on_bus` but status unknown at the final stop.

## External context
- `AlertHistory` is an in-memory class keyed by `(bus_id, stop_id)`, storing action and timestamp; it is passed to Stage 3.
- `ExternalContext` supplies weather and human-confirmation inputs to Stage 4.
- Its observed segment speed is compared strictly with the TRAIN-day median for that
  segment. For simulation, weather code `0` is treated as no weather flag; nonzero codes
  count as a weather flag because the simulator provides no separate traffic-flag series.
- The replay demo derives the per-segment speed median table from chronological TRAIN-day
  pings only and derives baseline residual buckets from TRAIN-day arrivals only.
- Stage 4 priority is confirmed human note, offline speed drop (safety), `long_stop`,
  `off_route`, low speed with weather/traffic context, then `unknown`.
- `ParentContext` contains only `child_id`, `stop_id`, and language and is passed to Stage 5.
- Weather for simulation is read from the simulator's per-day table; real weather will use a real source later.
- Traffic is derived from observed segment speed versus the historical segment median speed, not simulator internals.
- A reason is confirmed only when a dispatcher or attendant submits a note through BTrack, or the driver taps while speed is 0.
- No moving-driver input is required.

## Non-goals
Face recognition, live video analysis, boarding hardware, dispatcher app UI, billing.
