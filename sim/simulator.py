"""Generate deterministic, schema-compatible simulated bus data."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yaml

METERS_PER_DEGREE = 111_320.0
KILOMETERS_PER_DEGREE = 111.32
ROUTE_EARTH_RADIUS_KM = 6_371.0
MINIMUM_STOP_COUNT = 8


@dataclass(frozen=True)
class SimulationConfig:
    """Validated settings controlling simulation counts and distributions."""

    start_date: date
    timezone: ZoneInfo
    ping_interval_s: int
    stop_count_min: int
    stop_count_max: int
    start_lat: float
    start_lon: float
    route_lat_spacing_deg: float
    route_lon_spacing_deg: float
    route_initial_bearing: tuple[float, float]
    route_turn_angle_deg: float
    segment_length_km_min: float
    segment_length_km_max: float
    base_speed_kmh: float
    speed_variation: float
    scheduled_dwell_s: int
    dwell_min_s: int
    dwell_max_s: int
    gps_accuracy_min_m: float
    gps_accuracy_max_m: float
    gps_noise_scale: float
    gps_jump_probability: float
    gps_jump_min_m: float
    gps_jump_max_m: float
    dropout_probability: float
    dropout_min_s: int
    dropout_max_s: int
    incident_probability: float
    incident_durations: dict[str, tuple[int, int]]
    weather_codes: tuple[int, ...]
    weather_weights: tuple[float, ...]
    traffic_periods: tuple[dict[str, float], ...]
    default_traffic_multiplier: float
    departures: tuple[tuple[str, time], ...]
    stale_after_s: int
    offline_after_s: int


@dataclass(frozen=True)
class IncidentPlan:
    """A randomly selected incident, independent of GPS and prediction inputs."""

    kind: str
    stop_index: int
    duration_s: int


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a mapping")
    return value


def _float_pair(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{label} must contain exactly two values")
    return float(value[0]), float(value[1])


def _load_config(path: str | Path) -> SimulationConfig:
    """Read simulation settings and reject invalid or incomplete configuration."""
    with Path(path).open("r", encoding="utf-8") as config_file:
        raw = _mapping(yaml.safe_load(config_file), "config")
    sim = _mapping(raw.get("simulation"), "simulation")
    stage1 = _mapping(raw.get("stage1"), "stage1")
    weather = _mapping(sim.get("weather"), "simulation.weather")
    dropouts = _mapping(sim.get("dropouts"), "simulation.dropouts")
    jumps = _mapping(sim.get("gps_jumps"), "simulation.gps_jumps")
    incidents_raw = _mapping(sim.get("incidents"), "simulation.incidents")

    def integer(section: dict[str, Any], key: str) -> int:
        value = section.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Simulation setting {key} must be an integer")
        return value

    def number(section: dict[str, Any], key: str) -> float:
        value = section.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Simulation setting {key} must be numeric")
        return float(value)

    bounds = incidents_raw.get("durations_s")
    incident_durations: dict[str, tuple[int, int]] = {}
    if not isinstance(bounds, dict):
        raise ValueError("simulation.incidents.durations_s must be a mapping")
    for kind in ("long_stop", "road_closure", "breakdown"):
        interval = bounds.get(kind)
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError(f"Incident duration for {kind} must have two bounds")
        incident_durations[kind] = (int(interval[0]), int(interval[1]))

    weather_codes = weather.get("codes")
    weather_weights = weather.get("weights")
    periods = sim.get("traffic_periods")
    schedules = sim.get("departures")
    if not isinstance(weather_codes, list) or not isinstance(weather_weights, list):
        raise ValueError("Weather codes and weights must be lists")
    if len(weather_codes) != len(weather_weights) or not weather_codes:
        raise ValueError("Weather codes and weights must be non-empty and equal length")
    if not isinstance(periods, list) or not isinstance(schedules, dict):
        raise ValueError("Traffic periods and departure schedules are required")

    config = SimulationConfig(
        start_date=date.fromisoformat(str(sim["start_date"])),
        timezone=ZoneInfo(str(sim["timezone"])),
        ping_interval_s=integer(sim, "ping_interval_s"),
        stop_count_min=integer(sim, "stop_count_min"),
        stop_count_max=integer(sim, "stop_count_max"),
        start_lat=number(sim, "start_lat"),
        start_lon=number(sim, "start_lon"),
        route_lat_spacing_deg=number(sim, "route_lat_spacing_deg"),
        route_lon_spacing_deg=number(sim, "route_lon_spacing_deg"),
        route_initial_bearing=_float_pair(
            sim.get("route_initial_bearing_deg"), "route_initial_bearing_deg"
        ),
        route_turn_angle_deg=number(sim, "route_turn_angle_deg"),
        segment_length_km_min=number(sim, "segment_length_km_min"),
        segment_length_km_max=number(sim, "segment_length_km_max"),
        base_speed_kmh=number(sim, "base_speed_kmh"),
        speed_variation=number(sim, "speed_variation"),
        scheduled_dwell_s=integer(sim, "scheduled_dwell_s"),
        dwell_min_s=integer(sim, "dwell_min_s"),
        dwell_max_s=integer(sim, "dwell_max_s"),
        gps_accuracy_min_m=number(sim, "gps_accuracy_min_m"),
        gps_accuracy_max_m=number(sim, "gps_accuracy_max_m"),
        gps_noise_scale=number(sim, "gps_noise_scale"),
        gps_jump_probability=number(jumps, "probability_per_run"),
        gps_jump_min_m=number(jumps, "min_m"),
        gps_jump_max_m=number(jumps, "max_m"),
        dropout_probability=number(dropouts, "probability_per_run"),
        dropout_min_s=integer(dropouts, "min_duration_s"),
        dropout_max_s=integer(dropouts, "max_duration_s"),
        incident_probability=number(incidents_raw, "probability_per_run"),
        incident_durations=incident_durations,
        weather_codes=tuple(int(code) for code in weather_codes),
        weather_weights=tuple(float(weight) for weight in weather_weights),
        traffic_periods=tuple(_mapping(period, "traffic period") for period in periods),
        default_traffic_multiplier=number(sim, "default_traffic_multiplier"),
        departures=tuple(
            (mode, time.fromisoformat(str(schedules[mode])))
            for mode in ("morning_pickup", "afternoon_dropoff")
        ),
        stale_after_s=integer(stage1, "stale_after_s"),
        offline_after_s=integer(stage1, "offline_after_s"),
    )
    if config.ping_interval_s <= 0 or config.stop_count_min < MINIMUM_STOP_COUNT:
        raise ValueError("Ping interval must be positive and stop count minimum at least 8")
    if config.stop_count_max < config.stop_count_min:
        raise ValueError("Stop count maximum must not be less than minimum")
    if (
        config.dropout_min_s <= config.offline_after_s
        or config.dropout_max_s < config.dropout_min_s
    ):
        raise ValueError("Dropouts must exceed offline_after_s and have valid bounds")
    if not math.isclose(sum(config.weather_weights), 1.0, abs_tol=1e-6):
        raise ValueError("Weather weights must sum to 1")
    return config


def _distance_km(first: tuple[float, float], second: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return ROUTE_EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(haversine))


def _make_route(
    index: int, rng: np.random.Generator, config: SimulationConfig
) -> list[tuple[float, float]]:
    count = int(rng.integers(config.stop_count_min, config.stop_count_max + 1))
    route = [
        (
            config.start_lat + index * config.route_lat_spacing_deg,
            config.start_lon + index * config.route_lon_spacing_deg,
        )
    ]
    bearing = float(rng.uniform(*config.route_initial_bearing))
    for _ in range(count - 1):
        bearing += float(rng.uniform(-config.route_turn_angle_deg, config.route_turn_angle_deg))
        distance = float(rng.uniform(config.segment_length_km_min, config.segment_length_km_max))
        lat, lon = route[-1]
        lat += distance * math.cos(math.radians(bearing)) / KILOMETERS_PER_DEGREE
        lon += (
            distance
            * math.sin(math.radians(bearing))
            / (KILOMETERS_PER_DEGREE * math.cos(math.radians(lat)))
        )
        route.append((lat, lon))
    return route


def _draw_incident(
    rng: np.random.Generator,
    stop_count: int,
    probability: float,
    durations: dict[str, tuple[int, int]],
    ping_interval_s: int,
) -> IncidentPlan | None:
    """Draw incidents from an independent RNG using no model or GPS features."""
    if rng.random() >= probability:
        return None
    kind = str(rng.choice(tuple(durations)))
    lower, upper = durations[kind]
    return IncidentPlan(
        kind=kind,
        stop_index=int(rng.integers(0, stop_count - 1)),
        duration_s=_round_to_ping(int(rng.integers(lower, upper + 1)), ping_interval_s),
    )


def _traffic_multiplier(ts: datetime, config: SimulationConfig) -> float:
    local_hour = ts.astimezone(config.timezone).hour
    for period in config.traffic_periods:
        if float(period["start_hour"]) <= local_hour < float(period["end_hour"]):
            return float(period["multiplier"])
    return config.default_traffic_multiplier


def _heading(start: tuple[float, float], end: tuple[float, float]) -> float:
    east = math.radians(end[1] - start[1]) * math.cos(math.radians(start[0]))
    north = math.radians(end[0] - start[0])
    return math.degrees(math.atan2(east, north)) % 360


def _round_to_ping(seconds: float, interval: int) -> int:
    return max(interval, int(math.ceil(seconds / interval)) * interval)


def _simulate_run(
    route_index: int,
    day: date,
    mode: str,
    route: list[tuple[float, float]],
    rng: np.random.Generator,
    incident_rng: np.random.Generator,
    config: SimulationConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    bus_id = f"route_{route_index + 1:03d}_{mode}"
    departure_time = dict(config.departures)[mode]
    departure = datetime.combine(day, departure_time, config.timezone).astimezone(UTC)
    plan = _draw_incident(
        incident_rng,
        len(route),
        config.incident_probability,
        config.incident_durations,
        config.ping_interval_s,
    )
    scheduled: list[datetime] = [departure]
    for start, end in zip(route, route[1:], strict=False):
        travel_s = _distance_km(start, end) / config.base_speed_kmh * 3600
        scheduled.append(scheduled[-1] + timedelta(seconds=travel_s + config.scheduled_dwell_s))

    pings: list[dict[str, Any]] = []
    arrivals: list[dict[str, Any]] = []
    incidents: list[dict[str, Any]] = []
    current_time = departure

    def emit_phase(
        start: tuple[float, float],
        end: tuple[float, float],
        duration_s: int,
        speed_kmh: float,
    ) -> None:
        nonlocal current_time
        interval = config.ping_interval_s
        for elapsed in range(0, duration_s + 1, interval):
            ts = current_time + timedelta(seconds=elapsed)
            if pings and pings[-1]["ts"] == ts:
                continue
            fraction = elapsed / duration_s
            lat = start[0] + (end[0] - start[0]) * fraction
            lon = start[1] + (end[1] - start[1]) * fraction
            accuracy = float(rng.uniform(config.gps_accuracy_min_m, config.gps_accuracy_max_m))
            noise_sigma = accuracy * config.gps_noise_scale / METERS_PER_DEGREE
            lat += float(rng.normal(0, noise_sigma))
            lon += float(rng.normal(0, noise_sigma))
            pings.append(
                {
                    "bus_id": bus_id,
                    "ts": ts,
                    "lat": lat,
                    "lon": lon,
                    "speed_kmh": speed_kmh,
                    "heading": _heading(start, end) if speed_kmh else 0.0,
                    "accuracy_m": accuracy,
                }
            )
        current_time += timedelta(seconds=duration_s)

    def wait_at_stop(stop: tuple[float, float], duration_s: int) -> None:
        emit_phase(stop, stop, duration_s, 0.0)

    for stop_index, point in enumerate(route):
        arrivals.append(
            {
                "bus_id": bus_id,
                "stop_id": f"route_{route_index + 1:03d}_stop_{stop_index + 1:02d}",
                "date": day,
                "scheduled_arrival": scheduled[stop_index],
                "actual_arrival": current_time,
                "mode": mode,
            }
        )
        if stop_index == len(route) - 1:
            break
        dwell = _round_to_ping(
            int(rng.integers(config.dwell_min_s, config.dwell_max_s + 1)),
            config.ping_interval_s,
        )
        if plan and plan.stop_index == stop_index and plan.kind == "long_stop":
            wait_at_stop(point, dwell)
            start_incident = current_time
            wait_at_stop(point, plan.duration_s)
            incidents.append(_incident_row(bus_id, day, plan, start_incident, current_time))
        else:
            wait_at_stop(point, dwell)
        if plan and plan.stop_index == stop_index and plan.kind in {"road_closure", "breakdown"}:
            start_incident = current_time
            wait_at_stop(point, plan.duration_s)
            incidents.append(_incident_row(bus_id, day, plan, start_incident, current_time))
        end = route[stop_index + 1]
        multiplier = _traffic_multiplier(current_time, config)
        variation = float(rng.uniform(1 - config.speed_variation, 1 + config.speed_variation))
        speed = config.base_speed_kmh * variation / multiplier
        duration = _round_to_ping(_distance_km(point, end) / speed * 3600, config.ping_interval_s)
        emit_phase(point, end, duration, _distance_km(point, end) / (duration / 3600))

    run_duration = int((current_time - departure).total_seconds())
    if rng.random() < config.dropout_probability and pings:
        dropout = _round_to_ping(
            int(rng.integers(config.dropout_min_s, config.dropout_max_s + 1)),
            config.ping_interval_s,
        )
        start_offset = int(rng.integers(0, max(1, run_duration - dropout)))
        dropout_start = departure + timedelta(seconds=start_offset)
        dropout_end = dropout_start + timedelta(seconds=dropout)
        pings = [ping for ping in pings if not dropout_start <= ping["ts"] < dropout_end]

    if rng.random() < config.gps_jump_probability and len(pings) > 2:
        jump_index = int(rng.integers(1, len(pings) - 1))
        jump = pings[jump_index]
        distance_m = float(rng.uniform(config.gps_jump_min_m, config.gps_jump_max_m))
        angle = float(rng.uniform(0, 2 * math.pi))
        jump["lat"] += math.cos(angle) * distance_m / METERS_PER_DEGREE
        jump["lon"] += (
            math.sin(angle) * distance_m / (METERS_PER_DEGREE * math.cos(math.radians(jump["lat"])))
        )
    return pings, arrivals, incidents


def _incident_row(
    bus_id: str, day: date, plan: IncidentPlan, start: datetime, end: datetime
) -> dict[str, Any]:
    return {
        "bus_id": bus_id,
        "date": day,
        "type": plan.kind,
        "start_ts": start,
        "end_ts": end,
    }


def generate_data(
    routes: int, days: int, seed: int, config_path: str | Path = "config/bug_config.yaml"
) -> dict[str, pd.DataFrame]:
    """Generate the five requested parquet tables in memory with UTC timestamps."""
    if routes < 1 or days < 1:
        raise ValueError("routes and days must be positive")
    config = _load_config(config_path)
    route_rng = np.random.default_rng(np.random.SeedSequence([seed, 7]))
    route_geometries = [_make_route(index, route_rng, config) for index in range(routes)]
    route_rows: list[dict[str, Any]] = []
    stop_rows: list[dict[str, Any]] = []
    for route_index, route in enumerate(route_geometries):
        route_id = f"route_{route_index + 1:03d}"
        for point_index, (lat, lon) in enumerate(route):
            route_rows.append(
                {
                    "route_id": route_id,
                    "point_index": point_index,
                    "lat": lat,
                    "lon": lon,
                }
            )
        cumulative_offset_s = 0.0
        for stop_index, (lat, lon) in enumerate(route):
            if stop_index:
                start = route[stop_index - 1]
                travel_s = (
                    _distance_km(start, (lat, lon))
                    / config.base_speed_kmh
                    * 3600
                )
                cumulative_offset_s += travel_s + config.scheduled_dwell_s
            stop_rows.append(
                {
                    "route_id": route_id,
                    "stop_id": f"{route_id}_stop_{stop_index + 1:02d}",
                    "stop_sequence": stop_index + 1,
                    "lat": lat,
                    "lon": lon,
                    "scheduled_offset_s": int(round(cumulative_offset_s)),
                }
            )
    ping_rows: list[dict[str, Any]] = []
    arrival_rows: list[dict[str, Any]] = []
    incident_rows: list[dict[str, Any]] = []
    weather_rows: list[dict[str, Any]] = []
    first_day_pings: list[dict[str, Any]] = []

    for day_index in range(days):
        local_date = config.start_date + timedelta(days=day_index)
        weather_rng = np.random.default_rng(np.random.SeedSequence([seed, day_index, 11]))
        weather_code = int(
            weather_rng.choice(config.weather_codes, p=np.asarray(config.weather_weights))
        )
        weather_rows.append({"date": local_date, "weather_code": weather_code})
        for route_index, route in enumerate(route_geometries):
            for mode_index, (mode, _) in enumerate(config.departures):
                run_seed = [seed, day_index, route_index, mode_index, 17]
                ping_rng = np.random.default_rng(np.random.SeedSequence(run_seed))
                incident_rng = np.random.default_rng(
                    np.random.SeedSequence([seed, day_index, route_index, mode_index, 23])
                )
                pings, arrivals, incidents = _simulate_run(
                    route_index,
                    local_date,
                    mode,
                    route,
                    ping_rng,
                    incident_rng,
                    config,
                )
                ping_rows.extend(pings)
                arrival_rows.extend(arrivals)
                incident_rows.extend(incidents)
                if day_index == 0:
                    first_day_pings.extend(pings)

    schemas = {
        "routes": (
            route_rows,
            ["route_id", "point_index", "lat", "lon"],
        ),
        "stops": (
            stop_rows,
            ["route_id", "stop_id", "stop_sequence", "lat", "lon", "scheduled_offset_s"],
        ),
        "pings": (ping_rows, ["bus_id", "ts", "lat", "lon", "speed_kmh", "heading", "accuracy_m"]),
        "arrivals": (
            arrival_rows,
            ["bus_id", "stop_id", "date", "scheduled_arrival", "actual_arrival", "mode"],
        ),
        "incidents": (incident_rows, ["bus_id", "date", "type", "start_ts", "end_ts"]),
        "weather": (weather_rows, ["date", "weather_code"]),
        "sample_day": (
            first_day_pings,
            ["bus_id", "ts", "lat", "lon", "speed_kmh", "heading", "accuracy_m"],
        ),
    }
    return {name: pd.DataFrame(rows, columns=columns) for name, (rows, columns) in schemas.items()}


def main() -> None:
    """Parse CLI arguments and write simulated data; errors are reported by argparse."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", type=int, default=3, help="number of distinct routes")
    parser.add_argument("--days", type=int, default=60, help="number of simulated dates")
    parser.add_argument("--out", type=Path, default=Path("data/sim"), help="output directory")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    args = parser.parse_args()
    if args.routes < 1 or args.days < 1:
        parser.error("--routes and --days must be positive")
    try:
        tables = generate_data(args.routes, args.days, args.seed, args.config)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            table.to_parquet(args.out / f"{name}.parquet", index=False)
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
