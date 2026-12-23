"""Tests for typed Bug configuration loading."""

from pathlib import Path

import pytest
import yaml

from bug.config import load_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_load_valid_config() -> None:
    config = load_config(PROJECT_ROOT / "config" / "bug_config.yaml")

    assert config.stage1.offline_after_s == 300
    assert config.stage2.conformal_coverage == 0.8
    assert config.stage2.use_residual is True
    assert config.stage3.p_late_heads_up < config.stage3.p_late_alert
    assert (
        config.stage1.stale_after_s
        < config.stage1.offline_after_s
        < config.stage3.escalate_offline_s
    )


def test_missing_key_fails_loudly(tmp_path: Path) -> None:
    raw = yaml.safe_load((PROJECT_ROOT / "config" / "bug_config.yaml").read_text(encoding="utf-8"))
    del raw["stage1"]["offline_after_s"]
    path = tmp_path / "bug_config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(KeyError, match=r"stage1\.offline_after_s"):
        load_config(path)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda raw: raw["stage3"].update(
                p_late_heads_up=0.7,
                p_late_alert=0.6,
            ),
            "p_late_heads_up",
        ),
        (
            lambda raw: raw["stage1"].update(
                stale_after_s=300,
                offline_after_s=300,
            ),
            "stale_after_s",
        ),
        (
            lambda raw: raw["stage2"].update(conformal_coverage=1.0),
            "conformal_coverage",
        ),
        (
            lambda raw: raw["stage2"].update(quantiles=[0.9, 0.5, 0.1]),
            "stage2.quantiles",
        ),
        (
            lambda raw: raw["stage4"].update(traffic_speed_ratio_max=1.2),
            "traffic_speed_ratio_max",
        ),
        (
            lambda raw: raw["stage4"].update(breakdown_min_speed_drop_kmh=0.0),
            "breakdown_min_speed_drop_kmh",
        ),
        (
            lambda raw: raw["stage5"].update(languages=["en", "fr"]),
            "stage5.languages",
        ),
        (
            lambda raw: raw["evaluation"].update(train_fraction=0.7),
            "sum to 1.0",
        ),
        (
            lambda raw: raw["evaluation"].update(split_by="ping"),
            "split_by",
        ),
    ],
)
def test_bad_threshold_order(
    tmp_path: Path,
    mutate: object,
    message: str,
) -> None:
    raw = yaml.safe_load((PROJECT_ROOT / "config" / "bug_config.yaml").read_text(encoding="utf-8"))
    mutate(raw)  # type: ignore[operator]
    path = tmp_path / "bug_config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_config(path)
