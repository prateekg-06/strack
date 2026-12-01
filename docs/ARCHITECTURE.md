# Bug v2 Architecture

All stages read and write one shared **StatusRecord** per (bus_id, stop_id). Stages are chained, but Stage 4 also reads Stage 1 signals directly and Stage 3 reads child status from BTrack.

```mermaid
flowchart TD
    GPS[GPS pings + route + stops] --> S1[Stage 1 Trust]
    S1 -->|Fresh location + state| S2[Stage 2 Predict]
    S1 -->|signals: long stop, off-route, offline| S4[Stage 4 Explain]
    S2 -->|ETA p10/p50/p90| S3[Stage 3 Decide]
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
| 2 Predict | Fresh location, time, weather, speed, stops left, segment history | Baseline vs LightGBM quantile (p10/p50/p90) | ETA range per stop | Skip non-Fresh data. Baseline fallback. Must beat baseline |
| 3 Decide | ETA range, pickup window, child status, mode, alert history | p_late = share of ETA range beyond window; thresholds + cooldown | none / heads_up / delay_alert / status_unknown / escalate + next update time | Escalation by fixed rules only. No pickup alert if child already boarded |
| 4 Explain | Stage 1 signals, route, weather/traffic, human note | Rules suggest a cause; first alert says "cause being checked", then upgrades | Reason + source (auto / confirmed) | Never require input from a moving driver. Safety causes go to a person |
| 5 Communicate | StatusRecord, parent's stop and child | Templates for alerts; LLM only for Q&A and Hindi/English wording | Message | Verifier checks every time/number. Mismatch means template |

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
| Stage 2 fails | Scheduled time plus last known delay |
| Stage 4 gets no confirmation | "Cause being checked" |
| Stage 5 verifier fails | Plain template message |

## Mode logic (Stage 3)
- **Morning pickup:** parent waits at the stop. Alert on delay beyond the pickup window. Suppress if child status is `boarded`.
- **Afternoon drop-off:** parent times their arrival. Alert when ETA to the drop stop shifts materially. Include child status `on_bus` / `dropped`.

## Escalation rules (fixed, not learned)
Escalate to dispatcher when any holds: Offline longer than `escalate_offline_s`; delay beyond `escalate_delay_min`; reason class is `safety` or `breakdown_suspected`; child expected `on_bus` but status unknown at the final stop.

## Non-goals
Face recognition, live video analysis, boarding hardware, dispatcher app UI, billing.
