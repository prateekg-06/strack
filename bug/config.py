"""Typed configuration loading for Bug."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any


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
    use_model: bool = False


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
    ...
