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
from eval.stage1_eval_metrics import Counts, format_interval, rate, wilson_interval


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
        rows.append(
            f"| [simulated] {fault} | {counts.true_positive} | {counts.false_positive} | "
            f"{counts.false_negative} | {counts.true_negative} | "
            f"{precision:.3f} ({precision_ci}) | {recall:.3f} ({recall_ci}) |"
        )
    return rows


def render_report(
    seed: int,
    test_dates: list[date],
    metrics: dict[FaultName, Counts],
    clean_counts: Counter[DataState],
    confusion: Counter[tuple[DataState, DataState]],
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
        f"[simulated] Each fault type has {TRIALS_PER_FAULT} cases: "
        f"{TRIALS_PER_FAULT // 2} nominal positives and {TRIALS_PER_FAULT // 2} nominal negatives.",
        f"[simulated] Magnitudes are 1.5x, 1.1x, 0.9x, and 0.5x the configured threshold; "
        f"each receives independent +/-{MAGNITUDE_JITTER:.0%} jitter. Labels use the "
        "nominal magnitude, so below-threshold cases remain negatives.",
        "",
        "## Fault detection",
        "",
        "| Fault | TP | FP | FN | TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *_fault_rows(metrics),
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
            "[simulated] Rows are expected states; columns are Stage 1 output states. "
            "The matrix combines randomized injected/control cases and clean observations.",
            "",
            "| Expected / Predicted | fresh | stale | suspect | offline |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for expected in STATE_ORDER:
        cells = [str(confusion[(expected, predicted)]) for predicted in STATE_ORDER]
        lines.append(f"| [simulated] {expected} | " + " | ".join(cells) + " |")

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
        print(
            f"[simulated] {fault}: precision={precision:.3f} "
            f"(95% Wilson CI {precision_ci}; "
            f"TP={counts.true_positive}, FP={counts.false_positive}), "
            f"recall={recall:.3f} "
            f"(95% Wilson CI {recall_ci}; "
            f"TP={counts.true_positive}, FN={counts.false_negative}), "
            f"TN={counts.true_negative}"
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

    report = render_report(seed, test_dates, metrics, clean_counts, confusion)
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    print(f"[simulated] Wrote report: {destination}")
