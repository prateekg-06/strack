# Review Prompts for Claude and ChatGPT

How to use: give the reviewer the files named in each prompt (paste or attach). Run the **same prompt on both** and compare answers. Where they disagree, check the code or run a test yourself. Neither reviewer is ground truth, and neither can run your code unless you give it a code-execution tool.

---
## R1: Architecture review (before coding)
Attach: docs/ARCHITECTURE.md, docs/DATA_AND_EVAL.md, config/bug_config.yaml
```
You are a skeptical senior ML engineer. Review this architecture for a school-bus delay-prediction pipeline.
1. List logical flaws, missing failure cases, and contradictions between the docs and config.
2. Identify any place where the design could show parents confident but wrong information.
3. Check the evaluation plan for leakage or circularity.
4. Rank issues by severity (blocker / should fix / nice to have). Be specific; cite file and section.
Do not praise. If something is fine, skip it.
```

## R2: Per-stage code review
Attach: .github/copilot-instructions.md, the stage file, its tests
```
Review this stage against the hard rules in the instructions file.
1. Does the code violate any hard rule? Quote the line.
2. List edge cases the tests miss (empty input, duplicates, out-of-order, timezones, boundary thresholds).
3. Find bugs, off-by-one errors, and silent failure paths.
4. Suggest the minimum set of extra tests. Write them in pytest.
Report only real issues; say "none found" if so.
```

## R3: Evaluation honesty review
Attach: eval/REPORT.md, eval/*.py, sim/simulator.py
```
Audit the evaluation for honesty.
1. Is the split by day? Any leakage from train into test (features, thresholds, tuning)?
2. Are simulated delays generated independently of model features? Where might the model be learning the simulator's rules?
3. Is the baseline strong enough, or a straw man?
4. Are the claims in REPORT.md supported by the numbers shown? Flag any overclaim.
5. What would you need to see in REAL data to trust these results?
```

## R4: Safety and privacy review
Attach: bug/stage3_decide.py, bug/stage4_explain.py, bug/stage5_communicate/*
```
Review for safety and privacy.
1. Can any path send a wrong confident reason or time to a parent?
2. Can Offline/Suspect data ever produce a delay message?
3. Is escalation purely rule-based? Any path where a model alone triggers or suppresses escalation?
4. Does the LLM path leak other children's data or bypass the verifier?
5. Is any child data collected beyond child_id, stop_id, child_status?
```

## R5: Resume-claim check (before listing the project)
Attach: README.md, eval/REPORT.md, your draft resume bullets
```
Act as a technical interviewer. Compare my resume bullets to the repo and report.
1. Which claims are fully supported by the code and numbers?
2. Which overstate (e.g., simulated results phrased as real)?
3. Ask me 10 hard interview questions about this project, including about the baseline, data, and failures.
4. Rewrite my bullets so every claim is defensible and labeled [simulated] or [real].
```

## Comparing the two reviewers
Make a table of each finding: Claude says / ChatGPT says / verified by me (yes/no) / action. Fix only verified issues. Findings both reviewers raise independently deserve priority, but still verify.
