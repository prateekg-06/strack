# BTrack: Bug (delay-prediction pipeline for school buses)

BTrack tells parents what is happening when a school bus is late: whether the signal is trustworthy, when the bus will arrive, whether the delay matters, why it is happening, and how to say it clearly.
**Bug** is the AI/decision pipeline inside BTrack. It is a five-stage pipeline that reads and writes one shared status record per bus and stop.

> Status: college project. Results marked `[simulated]` come from simulated data.

## Problem
Parents get no timely, specific explanation when a bus is late. Existing GPS/RFID/camera products fail because data is unreliable, alerts are noisy or silent, explanations are missing, and systems are fragmented. See `docs/ARCHITECTURE.md`.

## The five stages
| Stage | Question | Module |
|---|---|---|
| 1 Trust | Can I believe this location? | `bug/stage1_trust.py` |
| 2 Predict | When will the bus arrive (with a range)? | `bug/stage2_predict/` |
| 3 Decide | Is this worth telling anyone? | `bug/stage3_decide.py` |
| 4 Explain | Why is it late? | `bug/stage4_explain.py` |
| 5 Communicate | How do I say it clearly and honestly? | `bug/stage5_communicate/` |

## Design rules
- Offline (no signal) means "status unknown", never "late".
- The ETA model must beat the baseline (schedule + current delay), or the baseline ships.
- Escalation uses fixed rules only. No model decides safety escalation alone.
- Critical alerts use templates. An LLM may only answer questions, and a verifier checks every number.
- No face recognition. No live video analysis. Minimal child data.

## Scope
- Must build: Stages 1, 2, 3 and template messages.
- Stretch: rule-based Stage 4, LLM Q&A in Stage 5.

## Repo layout
```
bug/            pipeline code
sim/            route and delay simulator
eval/           evaluation scripts and reports
tests/          pytest suite
config/         thresholds (bug_config.yaml)
docs/           architecture, data/eval spec, prompts
```

## Quick start
### Linux / macOS
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest
python -m sim.simulator --routes 3 --days 60 --out data/sim --seed 42
python -m eval.run_all --data data/sim
python -m bug.demo --replay data/sim/sample_day.parquet
python -m bug.demo --replay data/sim/sample_day.parquet \
  --outage 2025-01-06T02:00:00Z/2025-01-06T02:12:00Z --lang hi
```

### Windows PowerShell
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
python -m sim.simulator --routes 3 --days 60 --out data/sim --seed 42
python -m eval.run_all --data data/sim
python -m bug.demo --replay data/sim/sample_day.parquet
python -m bug.demo --replay data/sim/sample_day.parquet --outage 2025-01-06T02:00:00Z/2025-01-06T02:12:00Z --lang hi
```

The replay reads the adjacent `routes.parquet`, `stops.parquet`, `arrivals.parquet`,
`pings.parquet`, and optional `weather.parquet` files. It does not read incident labels.
Stage 2 uses a supplied fitted model only when available; otherwise its configured
history/model checks safely select the current-delay baseline.

## Honest limits
- Thresholds (5 to 10 min windows, 10 min cooldown) are starting hypotheses, not standards.
- Simulated delays are injected independently of model features to avoid circular evaluation.
- Boarding confirmation and human escalation belong to BTrack's app/process layer. Bug only consumes them.

## Docs
- `docs/ARCHITECTURE.md`: stages, flow, failure behavior
- `docs/DATA_AND_EVAL.md`: status record schema, data plan, metrics
- `docs/COPILOT_PROMPTS.md`: ordered prompts for GitHub Copilot
- `docs/REVIEW_PROMPTS.md`: prompts for Claude/ChatGPT assessment
