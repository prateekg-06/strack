"""Evaluate Stage 1 on held-out simulated days with independent fault injections."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from bug.config import load_config
from eval.stage1_eval_data import candidate_positions, load_test_runs
from eval.stage1_eval_metrics import run_clean_trials, run_fault_trials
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

    rng = np.random.default_rng(seed)
    metrics, confusion = run_fault_trials(runs, positions, config, rng)
    clean_counts, clean_confusion = run_clean_trials(runs, positions, config, rng)
    confusion.update(clean_confusion)
    print_results(
        seed,
        test_dates,
        len(runs),
        metrics,
        clean_counts,
        confusion,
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
