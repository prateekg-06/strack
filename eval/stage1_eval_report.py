"""Console and Markdown reporting for Stage 1 evaluation."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

from bug.schema import DataState
from eval.stage1_eval_data import (
    FAULT_NAMES,
    MAGNITUDE_JITTER,
    SIMULATED_DAYS,
    STATE_ORDER,
    TRIALS_PER_FAULT,
    FaultName,
)
from eval.stage1_eval_injection import FaultOutcome
from eval.stage1_eval_metrics import (
    CLEAR_ABOVE_RATIO,
    CLEAR_BELOW_RATIO,
    Counts,
    format_interval,
    rate,
    wilson_interval,
)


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
            "## Data-state confusion matrix",
            "",
            "[simulated] Rows are expected states; columns are detector-attributed states. "
            "For injected cases, each case's fault-specific detector maps a hit to that "
            "fault's state and a miss to fresh; this makes the matrix reconcile exactly with "
            "per-type counts. Clean observations retain Stage 1's actual output state.",
            "",
            "| Expected / Predicted | fresh | stale | suspect | offline |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for expected in STATE_ORDER:
        cells = [str(confusion[(expected, predicted)]) for predicted in STATE_ORDER]
        lines.append(f"| [simulated] {expected} | " + " | ".join(cells) + " |")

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
        off_route_false_negatives,
    )
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    print(f"[simulated] Wrote report: {destination}")
