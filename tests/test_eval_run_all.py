"""Tests for the unified eval.run_all report generator."""

from pathlib import Path

from eval.run_all import _format_stage2_model, _format_stage4, run


def test_run_all_writes_report_and_records_stage_failures_honestly(tmp_path: Path) -> None:
    out_file = tmp_path / "REPORT.md"

    def ok_model() -> dict[str, object]:
        return {
            "mae_min": 1.72,
            "baseline_mae_min": 4.05,
            "schedule_mae_min": 6.94,
            "coverage": 0.802,
            "use_model": True,
            "use_residual": True,
        }

    def broken_stage() -> object:
        raise RuntimeError("dependency blocked")

    outcomes = run(
        out_path=out_file,
        data_dir="data/sim",
        runners=[
            ("Stage 2 Model", "stage2_model_report.md", ok_model, _format_stage2_model),
            ("Stage 4 Explain", "stage4_report.md", broken_stage, _format_stage4),
        ],
    )

    assert [o.status for o in outcomes] == ["ok", "failed"]
    report = out_file.read_text(encoding="utf-8")
    assert "[simulated]" in report
    assert "Model MAE 1.72 min vs baseline 4.05 min vs schedule 6.94 min" in report
    assert "ERROR: RuntimeError: dependency blocked" in report
    assert "## Limits" in report
