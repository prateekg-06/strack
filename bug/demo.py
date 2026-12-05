"""Replay a simulated day through the five-stage Bug pipeline."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from bug.config import BugConfig, load_config
from bug.demo_data import (
    _as_datetime,
    _bus_route_id,
    _load_replay_inputs,
    _ping_records,
    _route_points,
    _stop_rows,
    _train_days,
)
from bug.pipeline import run
from bug.schema import (
    AlertHistory,
    ChildStatus,
    ExternalContext,
    Language,
    ParentContext,
    Ping,
)

logger = logging.getLogger(__name__)
_DISPLAY_TZ = ZoneInfo("Asia/Kolkata")


def _outage_window(value: str | None) -> tuple[datetime, datetime] | None:
    if value is None:
        return None
    parts = value.split("/", maxsplit=1)
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("outage must be START/END in ISO-8601 format")
    try:
        start, end = (
            _as_datetime(datetime.fromisoformat(part.replace("Z", "+00:00"))) for part in parts
        )
    except (TypeError, ValueError) as error:
        raise argparse.ArgumentTypeError(
            "outage endpoints must be timezone-aware ISO-8601 datetimes"
        ) from error
    if end <= start:
        raise argparse.ArgumentTypeError("outage END must be later than START")
    return start, end


def _target_stop(stops: Sequence[dict[str, Any]], now: datetime) -> dict[str, Any]:
    return next(
        (stop for stop in stops if stop["scheduled_arrival"] >= now),
        stops[-1],
    )


def _display_time(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.astimezone(_DISPLAY_TZ).strftime("%I:%M %p").lstrip("0")


def _eta_range(record: Any) -> str:
    if record.eta_p10 is None or record.eta_p50 is None or record.eta_p90 is None:
        return "-"
    return (
        f"{_display_time(record.eta_p10)} / {_display_time(record.eta_p50)} / "
        f"{_display_time(record.eta_p90)}"
    )


def _tick_times(
    pings: Sequence[Ping],
    outage: tuple[datetime, datetime] | None,
    cfg: BugConfig,
) -> list[datetime]:
    if not pings:
        return []
    start, end = pings[0].ts, pings[-1].ts
    if outage is not None and outage[0] <= end:
        end = max(
            end,
            outage[1] + timedelta(seconds=cfg.stage3.escalate_offline_s + 1),
        )
    interval = int(cfg.raw.get("simulation", {}).get("ping_interval_s", 10))
    interval = max(1, interval)
    ticks: list[datetime] = []
    tick = start
    while tick <= end:
        ticks.append(tick)
        tick += timedelta(seconds=interval)
    if ticks[-1] < end:
        ticks.append(end)
    return ticks


def replay_timeline(
    pings: Sequence[Ping],
    route: Sequence[tuple[float, float]],
    stops: Sequence[dict[str, Any]],
    external_context: ExternalContext,
    cfg: BugConfig,
    language: Language,
    outage: tuple[datetime, datetime] | None = None,
    train_errors: Mapping[int, Iterable[int]] | Iterable[int] = (),
    train_segment_medians_kmh: Mapping[str, float] | None = None,
    alert_history: AlertHistory | None = None,
    history_days: int = 0,
) -> Iterable[tuple[datetime, Any]]:
    """Yield per-tick status for the next scheduled stop, omitting outage pings."""
    if not pings:
        return
    filtered = [ping for ping in pings if outage is None or not outage[0] <= ping.ts < outage[1]]
    history = alert_history if alert_history is not None else AlertHistory()
    for now in _tick_times(pings, outage, cfg):
        stop = _target_stop(stops, now)
        child_status: ChildStatus = "on_bus" if stop["mode"] == "afternoon_dropoff" else "waiting"
        context = ParentContext(
            child_id="demo-child",
            stop_id=stop["stop_id"],
            language=language,
        )
        record = run(
            filtered,
            route,
            stops,
            child_status,
            context,
            external_context,
            now,
            cfg,
            history_days=history_days,
            train_errors=train_errors,
            train_segment_medians_kmh=train_segment_medians_kmh,
            alert_history=history,
        )
        yield now, record


def _replay_bus(
    replay: pd.DataFrame,
    routes: pd.DataFrame,
    stops: pd.DataFrame,
    arrivals: pd.DataFrame,
    weather: pd.DataFrame,
    train_errors: dict[int, list[int]],
    train_medians: dict[str, float],
    cfg: BugConfig,
    language: Language,
    outage: tuple[datetime, datetime] | None,
) -> None:
    timezone = ZoneInfo(str(cfg.raw["simulation"]["timezone"]))
    for bus_id_value, bus_frame in replay.groupby("bus_id", sort=True):
        bus_id = str(bus_id_value)
        pings = _ping_records(bus_frame)
        if not pings:
            continue
        run_date = pings[0].ts.astimezone(timezone).date()
        route = _route_points(routes, _bus_route_id(bus_id))
        stops_for_run = _stop_rows(stops, arrivals, bus_id, run_date)
        weather_rows = weather[pd.to_datetime(weather["date"]).dt.date == run_date]
        weather_code = int(weather_rows.iloc[0]["weather_code"]) if not weather_rows.empty else None
        context = ExternalContext(
            weather_code=weather_code,
            traffic_flag=False,
            human_note=None,
        )
        for now, record in replay_timeline(
            pings,
            route,
            stops_for_run,
            context,
            cfg,
            language,
            outage,
            train_errors,
            train_medians,
            history_days=len(_train_days(arrivals, cfg)),
        ):
            reason = f"{record.reason_code} ({record.reason_source})" if record.reason_code else "-"
            message = (record.message or "-").replace("\n", " ")
            print(
                f"{_display_time(now)} | {record.bus_id} | {record.stop_id} | "
                f"{record.data_state} | "
                f"{_eta_range(record)} | {record.action} | {reason} | {message}"
            )


def main() -> None:
    """Run the Parquet replay CLI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument(
        "--lang",
        choices=("en", "hi"),
        default="en",
        help="Parent message language",
    )
    parser.add_argument(
        "--outage",
        help="Remove pings in the half-open ISO-8601 interval START/END",
    )
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    args = parser.parse_args()
    try:
        cfg = load_config(args.config)
        outage = _outage_window(args.outage)
        replay, routes, stops, arrivals, weather, errors, medians = _load_replay_inputs(
            args.replay, cfg
        )
        print(
            "time(local) | bus | stop | state | ETA p10 / p50 / p90 | "
            "action | reason | message"
        )
        _replay_bus(
            replay,
            routes,
            stops,
            arrivals,
            weather,
            errors,
            medians,
            cfg,
            args.lang,
            outage,
        )
    except Exception as error:
        logger.exception("Simulated replay failed")
        parser.exit(2, f"Replay failed: {error}\n")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
