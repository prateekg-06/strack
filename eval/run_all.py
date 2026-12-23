"""Run all Bug evaluation stages and write a unified eval/REPORT.md."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StageOutcome:
    """Result summary for one evaluation stage run."""

    name: str
    report_file: str
    status: str
    summary: str
    error: str | None = None


def _run_stage(
    name: str,
    report_file: str,
    fn: Callable[[], Any],
    formatter: Callable[[Any], str],
) -> StageOutcome:
    """Execute one evaluation stage, recording errors explicitly instead of faking results."""
    try:
        result = fn()
        return StageOutcome(
            name=name,
            report_file=report_file,
            status="ok",
            summary=formatter(result),
        )
    except Exception as exc:
        return StageOutcome(
            name=name,
            report_file=report_file,
            status="failed",
            summary="did not run",
            error=f"{type(exc).__name__}: {exc}",
        )


def _format_stage1(_: Any) -> str:
    return "See stage1_report.md for precision/recall, CIs, and confusion matrices."


def _format_stage2_baseline(result: Any) -> str:
    if not isinstance(result, dict):
        return "See stage2_baseline_report.md."
    return (
        f"MAE {result['mae_min']:.2f} min, "
        f"median AE {result['median_absolute_error_min']:.2f} min, "
        f"coverage {result['coverage']:.3f}"
    )


def _format_stage2_model(result: Any) -> str:
    if not isinstance(result, dict):
        return "See stage2_model_report.md."
    return (
        f"Model MAE {result['mae_min']:.2f} min vs "
        f"baseline {result['baseline_mae_min']:.2f} min vs "
        f"schedule {result['schedule_mae_min']:.2f} min; "
        f"coverage {result['coverage']:.3f}; "
        f"use_model={result['use_model']}, use_residual={result['use_residual']}"
    )


def _format_stage3(result: Any) -> str:
    if not isinstance(result, dict):
        return "See stage3_report.md."
    pair = result.get("selected_pair")
    return f"selected_pair={pair}; see stage3_report.md for full TEST metrics."


def _format_stage4(result: Any) -> str:
    if not isinstance(result, dict):
        return "See stage4_report.md."
    return (
        f"samples={result['samples']}, unknown={result['unknown_count']}, "
        f"no-incident auto named={result['no_incident_named_without_confirmation']}, "
        f"confirmed={result['no_incident_named_with_confirmation']}"
    )


def _render_report(
    outcomes: list[StageOutcome],
    config_path: Path,
    routes: int,
    seed: int,
    data_dir: Path | None,
) -> str:
    timestamp = datetime.now(UTC).isoformat()
    lines = [
        "# BTrack / Bug Evaluation Report",
        "",
        f"[simulated] Generated at `{timestamp}` using config `{config_path}` "
        f"(routes={routes}, seed={seed}, chronological 60/20/20 day split).",
    ]
    if data_dir is not None:
        lines.append(
            f"[simulated] Note: `--data {data_dir}` was supplied; stage evaluators generate "
            "deterministic held-out simulated splits from `--config`, `--routes`, and `--seed`."
        )
    lines.extend(
        [
            "",
            "## Stage Summary",
            "",
            "| Stage | Status | Result `[simulated]` | Detailed report |",
            "|---|---|---|---|",
        ]
    )
    for outcome in outcomes:
        detail = outcome.summary if outcome.status == "ok" else f"ERROR: {outcome.error}"
        lines.append(
            f"| {outcome.name} | {outcome.status} | [simulated] {detail} | "
            f"`{outcome.report_file}` |"
        )
    lines.extend(
        [
            "",
            "## Limits",
            "",
            "- All metrics in this report are `[simulated]`; do not present them as "
            "real-world school bus performance.",
            "- Thresholds in `config/bug_config.yaml` are starting hypotheses, not standards.",
            "- Model evaluations must always be read beside the current-delay baseline "
            "and schedule-only reference.",
            "- Any stage marked `failed` above did not produce fresh metrics in this run.",
            "",
        ]
    )
    return "\n".join(lines)


def _default_runners(
    config_path: Path,
    routes: int,
    seed: int,
    report_dir: Path,
) -> list[tuple[str, str, Callable[[], Any], Callable[[Any], str]]]:
    def run_s1() -> Any:
        from eval.eval_stage1 import run as s1_run

        return s1_run(config_path, routes, seed, report_dir / "stage1_report.md")

    def run_s2_base() -> Any:
        from eval.eval_stage2 import run as s2_base_run

        return s2_base_run(config_path, routes, seed, report_dir / "stage2_baseline_report.md")

    def run_s2_model() -> Any:
        from eval.eval_stage2_model import run as s2_model_run

        return s2_model_run(config_path, routes, seed, report_dir / "stage2_model_report.md")

    def run_s3() -> Any:
        from eval.eval_stage3 import run as s3_run

        return s3_run(config_path, routes, seed, report_dir / "stage3_report.md")

    def run_s4() -> Any:
        from eval.eval_stage4 import run as s4_run

        return s4_run(config_path, routes, seed, report_dir / "stage4_report.md")

    return [
        ("Stage 1 Trust", "stage1_report.md", run_s1, _format_stage1),
        ("Stage 2 Baseline", "stage2_baseline_report.md", run_s2_base, _format_stage2_baseline),
        ("Stage 2 Model", "stage2_model_report.md", run_s2_model, _format_stage2_model),
        ("Stage 3 Decide", "stage3_report.md", run_s3, _format_stage3),
        ("Stage 4 Explain", "stage4_report.md", run_s4, _format_stage4),
    ]


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    out_path: str | Path = "eval/REPORT.md",
    data_dir: str | Path | None = None,
    runners: list[tuple[str, str, Callable[[], Any], Callable[[Any], str]]] | None = None,
) -> list[StageOutcome]:
    """Run evaluations and write eval/REPORT.md with honest [simulated] summaries."""
    cfg_path = Path(config_path)
    out = Path(out_path)
    report_dir = out.parent
    report_dir.mkdir(parents=True, exist_ok=True)
    stage_runners = (
        runners
        if runners is not None
        else _default_runners(cfg_path, routes, seed, report_dir)
    )
    outcomes = [
        _run_stage(name, report_file, fn, formatter)
        for name, report_file, fn, formatter in stage_runners
    ]
    report_text = _render_report(
        outcomes,
        cfg_path,
        routes,
        seed,
        Path(data_dir) if data_dir is not None else None,
    )
    out.write_text(report_text, encoding="utf-8")
    print(report_text)
    return outcomes


def main(argv: list[str] | None = None) -> None:
    """Parse CLI arguments, run all stage evaluations, and write eval/REPORT.md."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--data", type=Path, default=None, help="Optional simulated data path.")
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("eval/REPORT.md"))
    args = parser.parse_args(argv)
    run(args.config, args.routes, args.seed, args.out, args.data)


if __name__ == "__main__":
    main()
