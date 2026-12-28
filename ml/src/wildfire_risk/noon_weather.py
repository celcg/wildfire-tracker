"""Collect the noon weather that the Fire Weather Index needs for every Galicia cell."""

from argparse import ArgumentParser
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
from math import isfinite
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from .h3_grid import GridCell, build_h3_grid, load_geojson_boundary
from .weather_capture import LOCAL


# This endpoint joins archived and current forecasts. The regular one stops at 92 past days.
FORECAST_API = "https://historical-forecast-api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs"
# Solar noon in Galicia falls between about 12:10 and 12:50 UTC all year.
NOON_UTC = time(12)
# With 120 days the assumed starting dryness no longer changes the danger level.
HISTORY_DAYS = 120
FORECAST_DAYS = 2
BATCH_SIZE = 50
MAX_BYTES = 8_000_000
# The model grid is about 0.1 degrees wide. A larger gap means a wrong point.
MAX_OFFSET_DEGREES = 0.2
# Unit and plausible range. The FWI equations need wind in km/h.
VARIABLES = {
    "temperature_2m": ("°C", -40, 55),
    "relative_humidity_2m": ("%", 0, 100),
    "wind_speed_10m": ("km/h", 0, 250),
    "precipitation": ("mm", 0, 300),
}


@dataclass(frozen=True)
class NoonWeather:
    h3_cell: str
    day: date
    temperature_c: float
    humidity_pct: float
    wind_kmh: float
    rain_24h_mm: float


def forecast_url(cells: Sequence[GridCell], first_day: date, last_day: date) -> str:
    """Request whole UTC days, starting early enough for the first 24-hour rain."""
    return FORECAST_API + "?" + urlencode({
        "latitude": ",".join(f"{cell.weather_latitude:.6f}" for cell in cells),
        "longitude": ",".join(f"{cell.weather_longitude:.6f}" for cell in cells),
        "models": MODEL,
        "hourly": ",".join(VARIABLES),
        "wind_speed_unit": "kmh",
        "timezone": "GMT",
        "start_date": (first_day - timedelta(days=1)).isoformat(),
        "end_date": last_day.isoformat(),
    }, safe=",")


def noon_weather(point: object, cell: GridCell, first_day: date, last_day: date) -> list[NoonWeather]:
    """Extract every requested day or reject the whole point."""
    if not isinstance(point, dict) or point.get("utc_offset_seconds") != 0:
        raise ValueError("Expected forecast timestamps in UTC")
    for name, wanted in (("latitude", cell.weather_latitude), ("longitude", cell.weather_longitude)):
        returned = point.get(name)
        if type(returned) not in (int, float) or not abs(returned - wanted) <= MAX_OFFSET_DEGREES:
            raise ValueError(f"Forecast point does not match cell {cell.h3_cell}")
    hourly, units = point.get("hourly"), point.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise ValueError("Missing hourly forecast")
    stamps = hourly.get("time")
    if not isinstance(stamps, list) or not all(isinstance(stamp, str) for stamp in stamps):
        raise ValueError("Invalid forecast timestamps")
    positions = {stamp: index for index, stamp in enumerate(stamps)}
    if len(positions) != len(stamps):
        raise ValueError("Duplicate forecast timestamps")
    for name, (unit, _, _) in VARIABLES.items():
        if units.get(name) != unit:
            raise ValueError(f"Unexpected unit for {name}: {units.get(name)}")
        if not isinstance(hourly.get(name), list) or len(hourly[name]) != len(stamps):
            raise ValueError(f"Missing or invalid {name} series")

    def value(name: str, moment: datetime) -> float:
        stamp = moment.strftime("%Y-%m-%dT%H:%M")
        number = hourly[name][positions[stamp]] if stamp in positions else None
        _, lowest, highest = VARIABLES[name]
        if type(number) not in (int, float) or not isfinite(number) or not lowest <= number <= highest:
            raise ValueError(f"Incomplete or invalid forecast: {name} at {stamp}")
        return float(number)

    rows = []
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        noon = datetime.combine(day, NOON_UTC, timezone.utc)
        rows.append(NoonWeather(
            h3_cell=cell.h3_cell,
            day=day,
            temperature_c=value("temperature_2m", noon),
            humidity_pct=value("relative_humidity_2m", noon),
            wind_kmh=value("wind_speed_10m", noon),
            # Each precipitation value covers the hour that ends at its timestamp.
            rain_24h_mm=round(sum(
                value("precipitation", noon - timedelta(hours=hour)) for hour in range(24)
            ), 2),
        ))
    return rows


def fetch(url: str) -> tuple[object, float | None]:
    """Return the forecast and the quota cost declared by the provider."""
    with urlopen(url, timeout=30) as response:
        raw = response.read(MAX_BYTES + 1)
        cost = response.headers.get("X-RateLimit-Cost")
    if len(raw) > MAX_BYTES:
        raise ValueError("Forecast response exceeds size limit")
    return json.loads(raw), float(cost) if cost else None


def collect(
    cells: Sequence[GridCell],
    today: date,
    *,
    history_days: int = HISTORY_DAYS,
    load: Callable[[str], tuple[object, float | None]] = fetch,
) -> tuple[list[NoonWeather], float | None]:
    """Return the past days, today and tomorrow for all cells, or raise."""
    first_day = today - timedelta(days=history_days)
    last_day = today + timedelta(days=FORECAST_DAYS - 1)
    rows, costs = [], []
    for start in range(0, len(cells), BATCH_SIZE):
        batch = cells[start:start + BATCH_SIZE]
        payload, cost = load(forecast_url(batch, first_day, last_day))
        points = payload if isinstance(payload, list) else [payload]
        if len(points) != len(batch):
            raise ValueError("Unexpected number of forecast points")
        for point, cell in zip(points, batch, strict=True):
            rows.extend(noon_weather(point, cell, first_day, last_day))
        costs.append(cost)
    return rows, None if None in costs else sum(costs)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("output", type=Path, help="Local JSON file with one row per cell and day")
    parser.add_argument("--history-days", type=int, default=HISTORY_DAYS)
    args = parser.parse_args()
    if args.history_days < 0:
        parser.error("--history-days must not be negative")
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    generated_at = datetime.now(timezone.utc)
    today = generated_at.astimezone(LOCAL).date()
    rows, cost = collect(cells, today, history_days=args.history_days)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(json.dumps({
        "generated_at": generated_at.isoformat(),
        "today": today.isoformat(),
        "source": FORECAST_API,
        "model": MODEL,
        "quota_cost": cost,
        "rows": [{**asdict(row), "day": row.day.isoformat()} for row in rows],
    }, allow_nan=False), encoding="utf-8")
    temporary.replace(args.output)
    print(f"{len(cells)} cells, {len(rows)} rows, quota cost {cost}")


if __name__ == "__main__":
    main()
