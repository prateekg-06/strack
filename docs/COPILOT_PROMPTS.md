# Copilot Build Playbook

How to use: open the repo in VS Code, use Copilot Chat in **Agent/Edit mode**, and paste one prompt at a time, in order. After each one, run `pytest`, `ruff check .`, `mypy bug`, read the diff, and commit before moving on. Copilot reads `.github/copilot-instructions.md` automatically. Each prompt also names the docs to be safe.

**Rule:** do not move to the next prompt until tests pass. If Copilot invents thresholds, fields, or results, reject and re-prompt.

---
## Prompt 0: Scaffold
```
Read .github/copilot-instructions.md, docs/ARCHITECTURE.md, docs/DATA_AND_EVAL.md.
Create the project scaffold exactly as in the Layout section: empty modules with docstrings and function signatures only (no logic), tests/ folder with a conftest.py, pyproject.toml (ruff + mypy + pytest config), .gitignore (data/, .venv, __pycache__, models/), and data/.gitkeep.
Do not implement any logic yet. List the files you created.
```

## Prompt 1: Schema and config
```
Implement bug/schema.py and bug/config.py.
- schema.py: StatusRecord dataclass exactly as in docs/DATA_AND_EVAL.md, plus Ping dataclass, and enums/Literals for data_state, action, child_status, mode.
- config.py: load config/bug_config.yaml into typed dataclasses with validation (fail loudly on missing keys, p_late_heads_up < p_late_alert).
- Add tests/test_schema.py and tests/test_config.py (valid config, missing key, bad threshold order).
Do not hardcode any threshold in code.
```

## Prompt 2: Simulator
```
Implement sim/simulator.py with CLI: python -m sim.simulator --routes 3 --days 60 --out data/sim --seed 42.
Generate per route: a polyline, 8-15 stops, scheduled times. Per day: GPS pings every 10 s with noise, dwell times at stops, time-of-day traffic multiplier, a weather code, and random signal dropouts (stale/offline periods) and GPS jumps.
Inject incidents (long stop, road closure, breakdown) from a SEPARATE random process that does not use any Stage 2 feature. Write ground truth to parquet: pings.parquet, arrivals.parquet (actual arrival per stop), incidents.parquet (incident type + time, used only for evaluation).
Make it deterministic given --seed. Add tests for determinism and for the dropouts/jumps being present.
```

## Prompt 3: Stage 1 Trust
```
Implement bug/stage1_trust.py per docs/ARCHITECTURE.md.
Function: assess(pings, route, stops, now, cfg) -> TrustResult(location, data_state, signals).
Rules from config: stale_after_s, offline_after_s, max_speed_kmh, max_jump_m, off_route_m, long_stop_s.
States: fresh, stale, suspect (jump/impossible speed/off-route unexplained), offline (no pings beyond offline_after_s or no pings at all).
Signals list may include: long_stop, off_route, jump, stale.
Rules: handle empty input, duplicate and out-of-order pings, timezone-aware timestamps. Offline must NEVER be reported as late.
Write table-driven tests covering every state and edge case. Then write eval/eval_stage1.py that injects faults (not used for tuning) and prints precision/recall per fault type.
```

## Prompt 4: Stage 2 baseline and evaluation harness
```
Implement bug/stage2_predict/baseline.py and eval/eval_stage2.py.
Baseline: predicted arrival = scheduled time + current delay (delay measured at the last fresh ping). Output p10/p50/p90 using the empirical spread of baseline errors from the TRAIN split.
Evaluation harness: split by DAY (train/val/test, 60/20/20), compute MAE in minutes and p10-p90 coverage, print a table tagged [simulated]. Include tests for the split (no day appears in two splits).
Do not train any model yet.
```

## Prompt 5: Stage 2 LightGBM quantile model
```
Implement bug/stage2_predict/features.py and model.py.
Features from config stage2.features. Train three LightGBM quantile models (0.1, 0.5, 0.9). Enforce monotonic quantiles (p10 <= p50 <= p90). If history < min_history_days or the model errors, fall back to baseline and set eta_source="baseline".
Add the model to eval/eval_stage2.py and print baseline vs model MAE and coverage side by side, on the TEST split only. Report honestly if the model does NOT beat the baseline and keep the baseline as default in that case (config flag stage2.use_model).
Add tests: quantile order, fallback behavior, no non-Fresh data used.
```

## Prompt 6: Stage 3 Decide
```
Implement bug/stage3_decide.py per docs/ARCHITECTURE.md.
Function: decide(record_in, alert_history, cfg) -> StatusRecord with p_late, action, next_update_ts.
p_late = share of the ETA range (p10..p90, assume uniform or interpolate p50) beyond window_end. Actions: none, heads_up, delay_alert, status_unknown, escalate.
Rules: Offline/Suspect -> status_unknown (never delay_alert). morning_pickup: suppress delay alert if child_status == "boarded". afternoon_dropoff: alert on material ETA shift and include child status. Cooldown from config. Escalation by FIXED rules: offline > escalate_offline_s, delay > escalate_delay_min, safety reason, child expected on_bus but unknown at final stop.
Write table-driven tests for every action and every rule, including cooldown and boarded-suppression. Then eval/eval_stage3.py: precision/recall against logged late arrivals and alerts per parent per week, tagged [simulated].
```

## Prompt 7: Stage 5 templates and verifier (do before Stage 4)
```
Implement bug/stage5_communicate/templates.py and verifier.py.
Templates (en and hi) for: heads_up, delay_alert (with minutes late, reason or "cause being checked", next update time), status_unknown ("We lost the bus signal, checking now"), escalate, on_time. Include data-uncertainty wording when data_state is stale.
verifier.verify(message, record) -> bool: extracts all times and numbers from the message and checks each one exists in the StatusRecord (rounded as displayed). Mismatch -> caller must use the plain template.
Tests: correct message passes, tampered number fails, missing reason falls back to "cause being checked", Hindi templates render.
```

## Prompt 8: Stage 4 Explain (rule-based)
```
Implement bug/stage4_explain.py.
Function: explain(record, signals, weather, traffic, human_note) -> record with reason_code and reason_source.
Rules: long_stop -> long_stop; off_route -> route_change; low speed + traffic flag -> traffic; offline + prior speed drop -> breakdown_suspected; else unknown. A human_note overrides and sets reason_source="confirmed". First output is reason_source="auto" with message wording "cause being checked" until confirmed.
Safety reasons (config stage4.safety_reasons) must set action to escalate. Never require driver input.
Tests for each rule, override, and the escalation. eval/eval_stage4.py: accuracy vs incidents.parquet labels.
```

## Prompt 9: Pipeline and replay demo
```
Implement bug/pipeline.py and bug/demo.py.
pipeline.run(pings, route, stops, child_status, now, cfg) runs Stages 1-5 in order, with the failure behavior table in docs/ARCHITECTURE.md (each stage wrapped so a failure degrades gracefully, never crashes, never shows a confident wrong message).
demo.py: python -m bug.demo --replay data/sim/sample_day.parquet replays a day tick by tick and prints a timeline of data_state, ETA range, action, and message per stop. Optional: a Streamlit view in bug/app.py with a map (folium) and the message feed.
Add an integration test that replays a simulated day with an injected outage and asserts the message is "lost signal", not "late".
```

## Prompt 10 (stretch): LLM Q&A with verifier
```
Implement bug/stage5_communicate/qa.py behind config stage5.llm_enabled=false by default.
answer(question, record) builds a prompt containing ONLY the StatusRecord fields, calls a pluggable LLM client interface (inject a fake in tests), and runs verifier.verify on the output. If verification fails or the LLM errors, return the template answer. Never include other children's data. Tests with a fake LLM that returns a wrong time -> fallback.
```

## Prompt 11: Hardening and docs
```
Run ruff, mypy, pytest --cov. Fix issues without weakening tests. Add eval/run_all.py that runs all stage evals and writes eval/REPORT.md with tables tagged [simulated], baseline beside model, and a Limitations section. Update README quick start to match real commands. Do not claim any result you did not compute.
```

---
## Re-prompt snippets (when Copilot drifts)
- "You hardcoded a threshold. Move it to config/bug_config.yaml and read it via bug/config.py."
- "This leaks across the split. Split by day, then re-run the evaluation."
- "You treated Offline as delay. Per hard rule 2, return status_unknown."
- "You invented a result. Remove it; only report numbers computed by the eval scripts."
