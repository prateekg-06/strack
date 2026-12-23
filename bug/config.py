"""Typed configuration loading for Bug."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Stage1Config:
    stale_after_s: int
    offline_after_s: int
    max_speed_kmh: float
    max_jump_m: float
    off_route_m: float
    long_stop_s: int


@dataclass
class Stage2Config:
    quantiles: list[float]
    min_history_days: int
    stale_range_widened: bool
    features: list[str]
    stop_radius_m: float
    conformal_coverage: float
    use_model: bool = False
    use_residual: bool = False


@dataclass
class Stage3Config:
    pickup_window_min: int
    p_late_alert: float
    p_late_heads_up: float
    cooldown_s: int
    next_update_default_min: int
    escalate_offline_s: int
    escalate_delay_min: int


@dataclass
class Stage4Config:
    safety_reasons: list[str]
    traffic_speed_ratio_max: float = 0.75
    breakdown_min_speed_drop_kmh: float = 10.0


@dataclass
class Stage5Config:
    languages: list[str]
    llm_enabled: bool


@dataclass
class BugConfig:
    stage1: Stage1Config
    stage2: Stage2Config
    stage3: Stage3Config
    stage4: Stage4Config
    stage5: Stage5Config
    raw: dict[str, Any]


def load_config(path: str | Path = "config/bug_config.yaml") -> BugConfig:
    """Load and validate a Bug YAML configuration."""

    config_path = Path(path)
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        raw = yaml.safe_load(config_file)

    if not isinstance(raw, dict):
        raise ValueError("Config root must be a mapping")

    stage1 = _required_mapping(raw, "stage1")
    stage2 = _required_mapping(raw, "stage2")
    stage3 = _required_mapping(raw, "stage3")
    stage4 = _required_mapping(raw, "stage4")
    stage5 = _required_mapping(raw, "stage5")

    stage1_config = Stage1Config(
        stale_after_s=_required_int(stage1, "stale_after_s", "stage1"),
        offline_after_s=_required_int(stage1, "offline_after_s", "stage1"),
        max_speed_kmh=_required_float(stage1, "max_speed_kmh", "stage1"),
        max_jump_m=_required_float(stage1, "max_jump_m", "stage1"),
        off_route_m=_required_float(stage1, "off_route_m", "stage1"),
        long_stop_s=_required_int(stage1, "long_stop_s", "stage1"),
    )
    stage2_config = Stage2Config(
        quantiles=_required_float_list(stage2, "quantiles", "stage2"),
        min_history_days=_required_int(stage2, "min_history_days", "stage2"),
        stale_range_widened=_required_bool(stage2, "stale_range_widened", "stage2"),
        features=_required_string_list(stage2, "features", "stage2"),
        stop_radius_m=_required_float(stage2, "stop_radius_m", "stage2"),
        conformal_coverage=_required_float(stage2, "conformal_coverage", "stage2"),
        use_model=bool(stage2.get("use_model", False)),
        use_residual=bool(stage2.get("use_residual", False)),
    )
    if not 0.0 < stage2_config.conformal_coverage < 1.0:
        raise ValueError("stage2.conformal_coverage must be between 0 and 1")
    stage3_config = Stage3Config(
        pickup_window_min=_required_int(stage3, "pickup_window_min", "stage3"),
        p_late_alert=_required_float(stage3, "p_late_alert", "stage3"),
        p_late_heads_up=_required_float(stage3, "p_late_heads_up", "stage3"),
        cooldown_s=_required_int(stage3, "cooldown_s", "stage3"),
        next_update_default_min=_required_int(
            stage3, "next_update_default_min", "stage3"
        ),
        escalate_offline_s=_required_int(stage3, "escalate_offline_s", "stage3"),
        escalate_delay_min=_required_int(stage3, "escalate_delay_min", "stage3"),
    )
    stage4_config = Stage4Config(
        safety_reasons=_required_string_list(stage4, "safety_reasons", "stage4"),
        traffic_speed_ratio_max=_required_float(stage4, "traffic_speed_ratio_max", "stage4"),
        breakdown_min_speed_drop_kmh=_required_float(
            stage4, "breakdown_min_speed_drop_kmh", "stage4"
        ),
    )
    if not 0.0 < stage4_config.traffic_speed_ratio_max < 1.0:
        raise ValueError("stage4.traffic_speed_ratio_max must be between 0 and 1")
    if stage4_config.breakdown_min_speed_drop_kmh <= 0.0:
        raise ValueError("stage4.breakdown_min_speed_drop_kmh must be positive")
    stage5_config = Stage5Config(
        languages=_required_string_list(stage5, "languages", "stage5"),
        llm_enabled=_required_bool(stage5, "llm_enabled", "stage5"),
    )

    if not stage3_config.p_late_heads_up < stage3_config.p_late_alert:
        raise ValueError(
            "p_late_heads_up must be less than p_late_alert"
        )
    if not (
        stage1_config.stale_after_s
        < stage1_config.offline_after_s
        < stage3_config.escalate_offline_s
    ):
        raise ValueError(
            "stale_after_s must be less than offline_after_s, "
            "and offline_after_s must be less than escalate_offline_s"
        )

    return BugConfig(
        stage1=stage1_config,
        stage2=stage2_config,
        stage3=stage3_config,
        stage4=stage4_config,
        stage5=stage5_config,
        raw=raw,
    )


def _required_mapping(mapping: dict[str, Any], key: str) -> dict[str, Any]:
    if key not in mapping:
        raise KeyError(f"Missing required config key: {key}")
    value = mapping[key]
    if not isinstance(value, dict):
        raise ValueError(f"Config key '{key}' must be a mapping")
    return value


def _required_value(mapping: dict[str, Any], key: str, section: str) -> Any:
    if key not in mapping:
        raise KeyError(f"Missing required config key: {section}.{key}")
    return mapping[key]


def _required_int(mapping: dict[str, Any], key: str, section: str) -> int:
    value = _required_value(mapping, key, section)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Config key '{section}.{key}' must be an integer")
    return value


def _required_float(mapping: dict[str, Any], key: str, section: str) -> float:
    value = _required_value(mapping, key, section)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Config key '{section}.{key}' must be a number")
    return float(value)


def _required_bool(mapping: dict[str, Any], key: str, section: str) -> bool:
    value = _required_value(mapping, key, section)
    if not isinstance(value, bool):
        raise ValueError(f"Config key '{section}.{key}' must be a boolean")
    return value


def _required_string_list(
    mapping: dict[str, Any],
    key: str,
    section: str,
) -> list[str]:
    value = _required_value(mapping, key, section)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"Config key '{section}.{key}' must be a list of strings")
    return list(value)


def _required_float_list(
    mapping: dict[str, Any],
    key: str,
    section: str,
) -> list[float]:
    value = _required_value(mapping, key, section)
    if not isinstance(value, list) or not all(
        isinstance(item, (int, float)) and not isinstance(item, bool)
        for item in value
    ):
        raise ValueError(f"Config key '{section}.{key}' must be a list of numbers")
    return [float(item) for item in value]
