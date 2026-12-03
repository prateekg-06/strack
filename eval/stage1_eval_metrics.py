"""Trial aggregation, confidence intervals, and clean-sample evaluation."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import timedelta

import numpy as np

from bug.config import BugConfig
from bug.schema import DataState
from bug.stage1_trust import assess
from eval.stage1_eval_data import (
    CLEAN_SAMPLE_COUNT,
    FAULT_NAMES,
    MAGNITUDES,
    TRIALS_PER_FAULT,
    FaultName,
    RunData,
)
from eval.stage1_eval_injection import evaluate_fault_case, nominal_positive


class Counts:
    """Binary classification counts for one injected fault type."""

    def __init__(self) -> None:
        self.true_positive = 0
        self.false_positive = 0
        self.true_negative = 0
        self.false_negative = 0

    def add(self, expected: bool, detected: bool) -> None:
        """Add one labeled evaluation case."""
        if expected and detected:
            self.true_positive += 1
        elif expected:
            self.false_negative += 1
        elif detected:
            self.false_positive += 1
        else:
            self.true_negative += 1


def wilson_interval(
    successes: int, total: int, z_score: float = 1.96
) -> tuple[float, float] | None:
    """Return a two-sided Wilson score interval, or None when no cases exist."""
    if total == 0:
        return None
    if not 0 <= successes <= total:
        raise ValueError("successes must be between zero and total")
    proportion = successes / total
    z_squared = z_score * z_score
    denominator = 1 + z_squared / total
    center = (proportion + z_squared / (2 * total)) / denominator
    margin = (
        z_score
        * math.sqrt(proportion * (1 - proportion) / total + z_squared / (4 * total**2))
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def run_fault_trials(
    runs: Sequence[RunData],
    candidates: Sequence[tuple[int, int]],
    cfg: BugConfig,
    rng: np.random.Generator,
) -> tuple[dict[FaultName, Counts], Counter[tuple[DataState, DataState]]]:
    """Run 400 randomized fault/control cases per fault type."""
    metrics = {fault: Counts() for fault in FAULT_NAMES}
    confusion: Counter[tuple[DataState, DataState]] = Counter()
    repetitions = TRIALS_PER_FAULT // len(MAGNITUDES)
    if repetitions * len(MAGNITUDES) != TRIALS_PER_FAULT:
        raise ValueError("Trial count must be divisible by the number of magnitude bands")
    schedule = np.repeat(np.asarray(MAGNITUDES, dtype=float), repetitions)

    for fault in FAULT_NAMES:
        for nominal_magnitude in rng.permutation(schedule):
            run_index, position = candidates[int(rng.integers(len(candidates)))]
            expected, predicted, detected = evaluate_fault_case(
                fault, runs[run_index], position, float(nominal_magnitude), cfg, rng
            )
            metrics[fault].add(nominal_positive(float(nominal_magnitude)), detected)
            confusion[(expected, predicted)] += 1
    return metrics, confusion


def run_clean_trials(
    runs: Sequence[RunData],
    candidates: Sequence[tuple[int, int]],
    cfg: BugConfig,
    rng: np.random.Generator,
) -> tuple[Counter[DataState], Counter[tuple[DataState, DataState]]]:
    """Measure state outputs on sampled simulator pings without eval injections."""
    counts: Counter[DataState] = Counter()
    confusion: Counter[tuple[DataState, DataState]] = Counter()
    for _ in range(CLEAN_SAMPLE_COUNT):
        run_index, position = candidates[int(rng.integers(len(candidates)))]
        run = runs[run_index]
        prefix = run.pings[: position + 1]
        result = assess(prefix, run.route, run.stops, prefix[-1].ts + timedelta(seconds=1), cfg)
        counts[result.data_state] += 1
        confusion[("fresh", result.data_state)] += 1
    return counts, confusion


def format_interval(interval: tuple[float, float] | None) -> str:
    """Format a Wilson interval as a decimal range."""
    if interval is None:
        return "n/a"
    return f"{interval[0]:.3f}-{interval[1]:.3f}"


def rate(successes: int, total: int) -> str:
    """Format a rate or an explicit unavailable marker."""
    return f"{successes / total:.3f}" if total else "n/a"
