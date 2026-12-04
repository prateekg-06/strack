"""Evaluate Stage 1 on held-out simulated days with independent fault injections."""

from __future__ import annotations

import argparse
from pathlib import Path

from bug.config import load_config
from eval.stage1_eval_data import candidate_positions, load_test_runs
from eval.stage1_eval_metrics import (
    build_confusion_matrix,
    build_raw_confusion_matrix,
    rng_for,
    run_clean_trials,
    run_fault_trials,
)
from eval.stage1_eval_report import print_results


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage1_report.md",
) -> None:
    """Evaluate configured Stage 1 thresholds on 60 days' held-out simulated data."""
    config = load_config(config_path)
    runs, test_dates = load_test_runs(config_path, routes, seed)
    positions = candidate_positions(runs)
    if not positions:
        raise ValueError("Held-out test data has no eligible ping positions")

    metrics, outcomes_by_fault = run_fault_trials(runs, positions, config, seed)
    clean_counts, clean_suspects = run_clean_trials(
        runs, positions, config, rng_for(seed, "clean")
    )
    confusion = build_confusion_matrix(metrics, clean_counts)
    raw_confusion = build_raw_confusion_matrix(outcomes_by_fault, clean_counts)
    off_route_false_negatives = [
        outcome
        for outcome in outcomes_by_fault["off_route"]
        if outcome.positive and not outcome.detected
    ][:10]
    print_results(
        seed,
        test_dates,
        len(runs),
        metrics,
        clean_counts,
        confusion,
        raw_confusion,
        outcomes_by_fault,
        clean_suspects,
        off_route_false_negatives,
        report_path,
    )


def main() -> None:
    """Run held-out Stage 1 evaluation from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage1_report.md"))
    args = parser.parse_args()
    run(args.config, args.routes, args.seed, args.report)


if __name__ == "__main__":
    main()
