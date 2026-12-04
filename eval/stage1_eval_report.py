"""Console and Markdown reporting for Stage 1 evaluation."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

from bug.schema import DataState, Ping
from eval.stage1_eval_data import (
    FAULT_NAMES,
    MAGNITUDE_JITTER,
    SIMULATED_DAYS,
    STATE_ORDER,
    TRIALS_PER_FAULT,
    FaultName,
)
from eval.stage1_eval_injection import FaultOutcome, Stage1Observation
from eval.stage1_eval_metrics import (
    CLEAR_ABOVE_RATIO,
    CLEAR_BELOW_RATIO,
    RATIO_BUCKETS,
    Counts,
    format_interval,
    rate,
    ratio_bucket,
    wilson_interval,
)


def _sample_lines(fault: FaultName, outcomes: list[FaultOutcome], positive: bool) -> list[str]:
    """Format up to ten false-negative or false-positive samples."""
    unit = "s" if fault in ("stale_gap", "offline") else "m"
    errors = [
        outcome
        for outcome in outcomes
        if (outcome.positive and not outcome.detected)
        if positive
    ] if positive else [
        outcome for outcome in outcomes if not outcome.positive and outcome.detected
    ]
    label = "FN" if positive else "FP"
    lines = [
        f"[simulated] {fault} {label}: {min(10, len(errors))} sample(s) of "
        f"{len(errors)} total",
        "| Injected magnitude | Configured threshold | Ratio | Signals | State |",
        "|---:|---:|---:|---|---|",
    ]
    for outcome in errors[:10]:
        signals = ", ".join(outcome.signals) if outcome.signals else "none"
        lines.append(
            f"| [simulated] {outcome.magnitude:.3f}{unit} | "
            f"{outcome.threshold:.3f}{unit} | {outcome.magnitude_ratio:.3f} | "
            f"{signals} | {outcome.predicted_state} |"
        )
    if not errors:
        lines.append("| [simulated] none | - | - | - | - |")
    return lines


def _format_ping(ping: Ping) -> str:
    """Format exact ping values used by the Stage 1 rule trace."""
    return (
        f"[simulated] {ping.bus_id} ts={ping.ts.isoformat()} "
        f"lat={ping.lat:.7f} lon={ping.lon:.7f} speed={ping.speed_kmh:.3f}km/h "
        f"heading={ping.heading:.3f} accuracy={ping.accuracy_m:.3f}m"
    )


def _anomaly_lines(outcomes_by_fault: dict[FaultName, list[FaultOutcome]]) -> list[str]:
    """Render exact pings and measured rule traces for far-ratio errors."""
    anomalies: list[tuple[FaultName, str, FaultOutcome]] = []
    for fault, outcomes in outcomes_by_fault.items():
        anomalies.extend(
            (fault, "FN", outcome)
            for outcome in outcomes
            if outcome.positive and not outcome.detected and outcome.magnitude_ratio >= 1.3
        )
        anomalies.extend(
            (fault, "FP", outcome)
            for outcome in outcomes
            if not outcome.positive and outcome.detected and outcome.magnitude_ratio <= 0.7
        )
    lines = [
        "## Far-Ratio Error Traces",
        "",
        "[simulated] Any FN >=1.3x or FP <=0.7x is treated as a suspected bug. "
        "The trace compares the exact Stage 1 rule measurements with configured thresholds.",
        "",
    ]
    if not anomalies:
        lines.append("[simulated] No far-ratio false negatives or false positives occurred.")
        return lines
    for fault, label, outcome in anomalies:
        unit = "s" if fault in ("stale_gap", "offline") else "m"
        lines.extend(
            [
                f"### [simulated] {fault} {label}: magnitude={outcome.magnitude:.3f}{unit}; "
                f"threshold={outcome.threshold:.3f}{unit}; "
                f"ratio={outcome.magnitude_ratio:.3f}; state={outcome.predicted_state}; "
                f"signals={', '.join(outcome.signals) or 'none'}",
                f"[simulated] now={outcome.now.isoformat() if outcome.now else 'unknown'}; "
                f"fault rule detected={outcome.detected}",
            ]
        )
        lines.extend(f"[simulated] Rule trace: {step}" for step in outcome.trace)
        lines.append("[simulated] Exact rule-relevant pings:")
        lines.extend(_format_ping(ping) for ping in outcome.diagnostic_pings)
        if outcome.reason:
            lines.append(f"[simulated] Injection note: {outcome.reason}")
        lines.append("")
    return lines


def _matrix_lines(
    heading: str, explanation: str, matrix: Counter[tuple[DataState, DataState]]
) -> list[str]:
    """Render one expected-state by predicted-state confusion matrix."""
    lines = [
        f"## {heading}",
        "",
        f"[simulated] {explanation}",
        "",
        "| Expected / Predicted | fresh | stale | suspect | offline |",
        "|---|---:|---:|---:|---:|",
    ]
    for expected in STATE_ORDER:
        cells = [str(matrix[(expected, predicted)]) for predicted in STATE_ORDER]
        lines.append(f"| [simulated] {expected} | " + " | ".join(cells) + " |")
    return lines


def _end_to_end_lines(
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]],
    clean_counts: Counter[DataState],
) -> list[str]:
    """Render parent-facing outcomes, control mismatches, and route approximation counts."""
    lines = [
        "## How to read this report",
        "",
        "[simulated] Attributed recall is deflated by the evaluator's own injected "
        "position noise, clock skew, and along-route offsets; do not use it as a "
        "detector-quality claim. The clean false-alarm rate and end-to-end view below "
        "are the numbers to cite.",
        "",
        "## End-to-end view",
        "",
        "[simulated] A non-fresh result (stale, suspect, or offline) is counted as "
        "visible to a parent. Below-threshold control mismatches compare Stage 1's "
        "actual state against the state implied by the injected quantity, not an "
        "automatic fresh label.",
        "",
        "| Fault | Ratio >=1.3x ending non-fresh | Below-threshold control mismatches |",
        "|---|---:|---:|",
    ]
    for fault in FAULT_NAMES:
        outcomes = outcomes_by_fault[fault]
        clear_cases = [item for item in outcomes if item.magnitude_ratio >= CLEAR_ABOVE_RATIO]
        visible = sum(item.predicted_state != "fresh" for item in clear_cases)
        controls = [item for item in outcomes if item.magnitude_ratio < 1.0]
        mismatches = sum(
            item.expected_state is not None and item.predicted_state != item.expected_state
            for item in controls
        )
        lines.append(
            f"| [simulated] {fault} | {visible}/{len(clear_cases)} "
            f"({rate(visible, len(clear_cases))}) | {mismatches}/{len(controls)} "
            f"({rate(mismatches, len(controls))}) |"
        )

    clean_total = sum(clean_counts.values())
    clean_false_alarms = clean_total - clean_counts["fresh"]
    lines.extend(
        [
            "",
            f"[simulated] Clean-observation false-alarm rate (any non-fresh state): "
            f"{clean_false_alarms}/{clean_total} "
            f"({rate(clean_false_alarms, clean_total)}).",
            "",
        ]
    )
    off_route = outcomes_by_fault["off_route"]
    positive_off_route = [item for item in off_route if item.magnitude_ratio >= 1.0]
    route_approximation_misses = sum(
        item.route_geometry_distance_m is not None
        and item.route_geometry_distance_m < item.threshold
        for item in positive_off_route
    )
    measured_misses = sum(
        item.measured_route_distance_m is not None
        and item.measured_route_distance_m < item.threshold
        for item in positive_off_route
    )
    lines.append(
        f"[simulated] Of {len(positive_off_route)} positive off-route injections, "
        f"the route approximation alone measured {route_approximation_misses} below "
        f"the configured distance threshold; after injected location noise, "
        f"{measured_misses} measured below threshold."
    )
    lines.append("")
    return lines


def _diagnostic_lines(
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]],
    clean_suspects: list[Stage1Observation],
) -> list[str]:
    """Render sample errors, ratio buckets, concentration, and clean suspect traces."""
    lines = ["## False-Negative and False-Positive Samples", ""]
    for fault in FAULT_NAMES:
        outcomes = outcomes_by_fault[fault]
        lines.extend(_sample_lines(fault, outcomes, positive=True))
        lines.append("")
        lines.extend(_sample_lines(fault, outcomes, positive=False))
        lines.append("")

    lines.extend(
        [
            "## Error Histogram by Ratio",
            "",
            "[simulated] Buckets are half-open: <0.7, [0.7,0.9), [0.9,1.0), "
            "[1.0,1.1), [1.1,1.3), and >=1.3.",
            "",
            "| Fault | Error | <0.7 | 0.7-0.9 | 0.9-1.0 | 1.0-1.1 | 1.1-1.3 | >=1.3 |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    near_total = 0
    error_total = 0
    far_fn_total = 0
    far_fp_total = 0
    for fault in FAULT_NAMES:
        outcomes = outcomes_by_fault[fault]
        for label, cases in (
            ("FN", [item for item in outcomes if item.positive and not item.detected]),
            ("FP", [item for item in outcomes if not item.positive and item.detected]),
        ):
            histogram = Counter(ratio_bucket(item.magnitude_ratio) for item in cases)
            lines.append(
                f"| [simulated] {fault} | {label} | "
                + " | ".join(str(histogram[bucket]) for bucket in RATIO_BUCKETS)
                + " |"
            )
            error_total += len(cases)
            near_total += sum(0.9 <= item.magnitude_ratio < 1.1 for item in cases)
        far_fn_total += sum(
            item.positive and not item.detected and item.magnitude_ratio >= 1.3
            for item in outcomes
        )
        far_fp_total += sum(
            not item.positive and item.detected and item.magnitude_ratio <= 0.7
            for item in outcomes
        )
    concentration = "near ratio 1.0" if near_total > error_total / 2 else "outside ratio 0.9-1.1"
    lines.extend(
        [
            "",
            f"[simulated] Overall assessment: errors concentrate {concentration} "
            f"({near_total}/{error_total} errors are in [0.9,1.1)); "
            f"clear far-ratio suspected bugs: {far_fn_total} FN >=1.3x and "
            f"{far_fp_total} FP <=0.7x. Ten-second ping spacing is relevant to "
            "time observations; injected clock skew is also shown in the traces. "
            "Location samples include both injected measurement noise and the "
            "simulator's GPS noise/jump behavior.",
            "",
            *_anomaly_lines(outcomes_by_fault),
            "",
            "## Raw Versus Attributed Differences",
            "",
            "[simulated] The attributed matrix records only the injected fault's "
            "detector (hit -> its target state, miss -> fresh). The raw matrix uses "
            "the complete Stage 1 state, so unrelated speed, jump, off-route, stale, "
            "or offline rules can move cases into another state.",
            "",
            "| Fault | Cases where raw state differs from attributed state | "
            "Rule/signal causes among differences |",
            "|---|---:|---|",
        ]
    )
    targets: dict[FaultName, DataState] = {
        "stale_gap": "stale",
        "jump": "suspect",
        "off_route": "suspect",
        "offline": "offline",
    }
    for fault in FAULT_NAMES:
        differences = [
            item
            for item in outcomes_by_fault[fault]
            if item.predicted_state != (targets[fault] if item.detected else "fresh")
        ]
        speed_cases = [
            item
            for item in differences
            if any(step.startswith("speed=") and ": True " in step for step in item.trace)
        ]
        causes: Counter[str] = Counter()
        for item in differences:
            if item in speed_cases:
                causes["speed rule"] += 1
            elif item.signals:
                causes.update(item.signals)
            else:
                causes["state precedence / no fault signal"] += 1
        cause_summary = ", ".join(
            f"{cause}={count}" for cause, count in sorted(causes.items())
        ) or "none"
        lines.append(
            f"| [simulated] {fault} | {len(differences)} | {cause_summary} |"
        )

    lines.extend(["", "## Clean Suspect Observations", ""])
    if not clean_suspects:
        lines.append("[simulated] No clean suspect observations occurred.")
    for index, observation in enumerate(clean_suspects, start=1):
        if "jump" in observation.signals:
            cause = (
                "consistent with a simulator-native GPS jump: the jump rule fired. "
                "The simulator does not tag the originating ping, so this is evidence "
                "of consistency rather than a definitive provenance label."
            )
        elif "off_route" in observation.signals:
            cause = "consistent with route/GPS position noise; see the measured route distance."
        elif any("speed=" in step and ": True " in step for step in observation.trace):
            cause = "the speed rule explains this suspect state; GPS noise/jump is not needed."
        else:
            cause = "the captured rule trace does not implicate a GPS jump or noise."
        lines.extend(
            [
                f"[simulated] Clean suspect {index}: state={observation.data_state}; "
                f"signals={', '.join(observation.signals) or 'none'}; explanation: {cause}",
                f"[simulated] now={observation.now.isoformat()}",
            ]
        )
        lines.extend(f"[simulated] Rule trace: {step}" for step in observation.trace)
        lines.append("[simulated] Exact rule-relevant pings:")
        lines.extend(_format_ping(ping) for ping in observation.pings)
        lines.append("")
    return lines


def _fault_rows(metrics: dict[FaultName, Counts]) -> list[str]:
    """Render the table rows for per-fault precision and recall."""
    rows: list[str] = []
    for fault in FAULT_NAMES:
        counts = metrics[fault]
        precision_total = counts.true_positive + counts.false_positive
        recall_total = counts.true_positive + counts.false_negative
        precision = counts.true_positive / precision_total if precision_total else 0.0
        recall = counts.true_positive / recall_total if recall_total else 0.0
        precision_ci = format_interval(wilson_interval(counts.true_positive, precision_total))
        recall_ci = format_interval(wilson_interval(counts.true_positive, recall_total))
        clear_recall = rate(counts.clear_positive_detected, counts.clear_positive_total)
        clear_below_far = rate(counts.clear_negative_detected, counts.clear_negative_total)
        rows.append(
            f"| [simulated] {fault} | {counts.true_positive} | {counts.false_positive} | "
            f"{counts.false_negative} | {counts.true_negative} | "
            f"{precision:.3f} ({precision_ci}) | {recall:.3f} ({recall_ci}) | "
            f"{clear_recall} ({counts.clear_positive_detected}/{counts.clear_positive_total}) | "
            f"{clear_below_far} ({counts.clear_negative_detected}/{counts.clear_negative_total}) |"
        )
    return rows


def render_report(
    seed: int,
    test_dates: list[date],
    metrics: dict[FaultName, Counts],
    clean_counts: Counter[DataState],
    confusion: Counter[tuple[DataState, DataState]],
    raw_confusion: Counter[tuple[DataState, DataState]],
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]],
    clean_suspects: list[Stage1Observation],
    off_route_false_negatives: list[FaultOutcome],
) -> str:
    """Build the complete tagged Markdown evaluation report."""
    clean_total = sum(clean_counts.values())
    lines = [
        "# Stage 1 Evaluation",
        "",
        "[simulated] Evaluation uses 60 simulated days; only the chronological final 20% "
        "is scored.",
        f"[simulated] Seed: `{seed}`. Test dates: `{test_dates[0]}` through "
        f"`{test_dates[-1]}` ({len(test_dates)} days).",
        f"[simulated] Each fault type has {TRIALS_PER_FAULT} cases; labels use actual "
        "injected magnitude relative to the configured threshold (positive at >= 1.0x).",
        f"[simulated] Magnitudes are 1.5x, 1.1x, 0.9x, and 0.5x the configured threshold; "
        f"each receives independent +/-{MAGNITUDE_JITTER:.0%} jitter.",
        "[simulated] Injected locations also receive independent Gaussian measurement "
        "noise (20% of the relevant distance threshold); stale/offline trials receive "
        "Gaussian clock skew (25% of the time threshold).",
        "",
        *_end_to_end_lines(outcomes_by_fault, clean_counts),
        "## Fault detection",
        "",
        "| Fault | TP | FP | FN | TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) | "
        "Recall >=1.3x | False alarm <=0.7x |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *_fault_rows(metrics),
        "",
        f"[simulated] Clearly-above recall uses actual ratios >= {CLEAR_ABOVE_RATIO:.1f}x; "
        f"clearly-below false-alarm rate uses actual ratios <= {CLEAR_BELOW_RATIO:.1f}x.",
        "",
        "## Un-injected clean-data false alarms",
        "",
        f"[simulated] {clean_total} randomized observations from test-day simulator pings; "
        "all are treated as expected fresh because the evaluation adds no fault.",
        "",
        "| Predicted state on clean observations | Count | Rate of clean observations |",
        "|---|---:|---:|",
    ]
    for state in STATE_ORDER:
        count = clean_counts[state]
        lines.append(
            f"| [simulated] {state} | {count} | {rate(count, clean_total)} "
            f"({count}/{clean_total}) |"
        )

    lines.extend(
        [
            "",
            "",
        ]
    )
    lines.extend(
        _matrix_lines(
            "Attributed Confusion Matrix",
            "Rows are expected states; columns use only the injected fault's "
            "detector (hit -> its target state, miss -> fresh). Clean observations "
            "retain Stage 1's actual output state.",
            confusion,
        )
    )
    lines.extend(
        [
            "",
            *_matrix_lines(
                "Raw End-to-End Confusion Matrix",
                "Rows are expected states; columns are Stage 1's actual returned "
                "data_state for every injected and clean observation. Below-threshold "
                "controls use the state implied by the injected quantity (e.g. "
                "120-300s silence is stale); clean observations are expected fresh.",
                raw_confusion,
            ),
        ]
    )

    lines.extend(["", "## Off-route false-negative samples", ""])
    if off_route_false_negatives:
        lines.extend(
            [
                "| Actual magnitude / threshold | Reason not detected |",
                "|---:|---|",
            ]
        )
        for outcome in off_route_false_negatives:
            lines.append(f"| {outcome.magnitude_ratio:.3f}x | {outcome.reason} |")
    else:
        lines.append("[simulated] No off-route false negatives occurred.")

    lines.extend(["", *_diagnostic_lines(outcomes_by_fault, clean_suspects)])

    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "- [simulated] All pings, routes, native simulator dropouts/jumps, and injected "
            "fault cases are synthetic and generated from the same simulator; these results "
            "do not establish real-world performance.",
            "- [simulated] Route geometry is approximated by the run's un-injected GPS track "
            "because the simulator does not export a separate route table.",
            "- [simulated] Boundary jitter is synthetic. Counts are repeated randomized "
            "scenarios over a limited set of test-day runs, so Wilson intervals do not account "
            "for all dependence between cases.",
            "- [simulated] Added measurement noise is deliberately a stress perturbation and "
            "is not calibrated to a real device's GPS or clock error distribution.",
            "- [simulated] Labels derive from the same thresholds the code uses, so this "
            "checks implementation against the spec, not whether the thresholds are right.",
            "- Thresholds were taken as configured and were not tuned using these test results.",
            "",
        ]
    )
    return "\n".join(lines)


def print_results(
    seed: int,
    test_dates: list[date],
    run_count: int,
    metrics: dict[FaultName, Counts],
    clean_counts: Counter[DataState],
    confusion: Counter[tuple[DataState, DataState]],
    raw_confusion: Counter[tuple[DataState, DataState]],
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]],
    clean_suspects: list[Stage1Observation],
    off_route_false_negatives: list[FaultOutcome],
    report_path: str | Path,
) -> None:
    """Print all tagged metrics and persist the Markdown report."""
    clean_total = sum(clean_counts.values())
    print(
        f"[simulated] Stage 1 evaluation: seed={seed}, generated_days={SIMULATED_DAYS}, "
        f"test_days={len(test_dates)} ({test_dates[0]}..{test_dates[-1]}), "
        f"runs={run_count}, injected_cases_per_fault={TRIALS_PER_FAULT}"
    )
    for fault in FAULT_NAMES:
        counts = metrics[fault]
        precision_total = counts.true_positive + counts.false_positive
        recall_total = counts.true_positive + counts.false_negative
        precision = counts.true_positive / precision_total if precision_total else 0.0
        recall = counts.true_positive / recall_total if recall_total else 0.0
        precision_ci = format_interval(wilson_interval(counts.true_positive, precision_total))
        recall_ci = format_interval(wilson_interval(counts.true_positive, recall_total))
        clear_recall = rate(counts.clear_positive_detected, counts.clear_positive_total)
        clear_below_far = rate(counts.clear_negative_detected, counts.clear_negative_total)
        print(
            f"[simulated] {fault}: precision={precision:.3f} "
            f"(95% Wilson CI {precision_ci}; "
            f"TP={counts.true_positive}, FP={counts.false_positive}), "
            f"recall={recall:.3f} "
            f"(95% Wilson CI {recall_ci}; "
            f"TP={counts.true_positive}, FN={counts.false_negative}), "
            f"TN={counts.true_negative}, "
            f"recall_at_>=1.3x={clear_recall} "
            f"({counts.clear_positive_detected}/{counts.clear_positive_total}), "
            f"false_alarm_at_<=0.7x={clear_below_far} "
            f"({counts.clear_negative_detected}/{counts.clear_negative_total})"
        )
    print(f"[simulated] Clean un-injected observations: {clean_total}")
    for state in ("stale", "suspect", "offline"):
        count = clean_counts[state]
        print(
            f"[simulated] Clean false alarm {state}: {count}/{clean_total} "
            f"({rate(count, clean_total)})"
        )
    print("[simulated] Data-state confusion matrix (rows=expected, columns=predicted):")
    print("[simulated] expected\\predicted " + " ".join(STATE_ORDER))
    for expected in STATE_ORDER:
        cells = " ".join(str(confusion[(expected, predicted)]) for predicted in STATE_ORDER)
        print(f"[simulated] {expected} {cells}")

    print("[simulated] Off-route false-negative samples:")
    for index, outcome in enumerate(off_route_false_negatives, start=1):
        print(
            f"[simulated] off_route FN {index}: magnitude={outcome.magnitude_ratio:.3f}x; "
            f"{outcome.reason}"
        )

    report = render_report(
        seed,
        test_dates,
        metrics,
        clean_counts,
        confusion,
        raw_confusion,
        outcomes_by_fault,
        clean_suspects,
        off_route_false_negatives,
    )
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    print(report)
    print(f"[simulated] Wrote report: {destination}")
