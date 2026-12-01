# Copilot instructions for BTrack / Bug

You are helping build **Bug**, a five-stage delay-prediction pipeline for school buses (college project). Read `docs/ARCHITECTURE.md` and `docs/DATA_AND_EVAL.md` before generating code. They are the source of truth.

## Stack and style
- Python 3.11+, type hints everywhere, dataclasses or pydantic for contracts.
- pandas/numpy, LightGBM for Stage 2, pytest for tests, ruff + mypy clean.
- Small pure functions. No global state. Thresholds come from `config/bug_config.yaml`, never hardcoded.
- Docstrings state inputs, outputs, and failure behavior. Keep modules under about 250 lines.

## Layout
```
bug/schema.py  bug/config.py  bug/stage1_trust.py
bug/stage2_predict/{baseline.py,model.py,features.py}
bug/stage3_decide.py  bug/stage4_explain.py
bug/stage5_communicate/{templates.py,verifier.py,qa.py}
bug/pipeline.py  bug/demo.py
sim/simulator.py  eval/*.py  tests/test_*.py
```

## Hard rules (never violate)
1. Shared contract is `StatusRecord` in `bug/schema.py`. Do not invent extra fields without updating docs.
   Required additions: `scheduled_arrival`, `current_delay_s`, and `offline_s`.
   `AlertHistory`, `ExternalContext`, and `ParentContext` are separate from `StatusRecord`.
2. **Offline means "status unknown", never "late".** Stage 2 and Stage 3 must not treat Offline/Suspect data as a delay.
   Offline begins after 300 seconds of silence; `offline_s = now - last_ping_ts`.
3. Stage 2 must always compute a **baseline** (scheduled time + current delay) and the model must be compared against it. If history is below `min_history_days` or the model fails, use the baseline and set `eta_source="baseline"`.
   Baseline p50 = scheduled arrival + delay at the last Fresh ping. Baseline p10/p90 use train-only empirical error quantiles bucketed by stops remaining.
   Stale uses a widened baseline, Suspect and Offline have no ETA.
4. Stage 2 outputs a range (p10/p50/p90), not a single number.
   Stale ranges widen proportionally to staleness; Suspect and Offline emit no ETA.
5. Stage 3: do not send a pickup-delay alert if `child_status == "boarded"`. Escalation uses **fixed rules only**, never a model.
   Calculate p_late through the documented piecewise-linear CDF. Stale is heads_up only.
6. Stage 4: never require input from a moving driver. First alert says "cause being checked", then upgrades when confirmed. Safety reasons always escalate to a person.
   Confirmed means a dispatcher/attendant app note or a stopped driver's tap (speed 0).
7. Stage 5: critical alerts are **templates**. Any LLM output must pass the verifier; every time and number must match the `StatusRecord`, else fall back to the template.
   Use separate `ParentContext(child_id, stop_id, language)`; keep child data at these fields only.
8. **Do not add face recognition, video analysis, or collection of child data beyond `child_id`, `stop_id`, `child_status`.**
9. Split data by **day**, never by ping. No leakage. Never tune on the test split.
   Use chronological 60% train / 20% validation / 20% test splits with seed 42.
   All datetimes are timezone-aware UTC internally; reject naive datetimes and display in Asia/Kolkata.
10. Tag every reported result `[simulated]` or `[real]` and always report the baseline beside the model.

## Testing
- Every stage ships with pytest tests including edge cases: no pings, duplicate timestamps, out-of-order pings, impossible jumps, DST/timezone, empty history.
- Property or table-driven tests for Stage 3 decisions and the Stage 5 verifier.
- Do not mock away the logic under test.

## When unsure
Ask a clarifying question or leave a `TODO(question)` comment. Do not invent thresholds, data, or results. Say what is assumed.
