"""Select a complete IFS run with evidence of availability before issuance."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from math import isfinite

from .weather_capture import issuance_utc


IFS_HOURS = (12, 6, 0)
VARIABLES = ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "precipitation")
PUBLICATION_MARGIN = timedelta(minutes=10)


@dataclass
class IFSSelection:
    reference_time: datetime | None
    available_at: datetime | None
    points: list[dict]
    rejected: dict[int, str]


def validate_ifs_points(payload: object, target_day: date, point_count: int) -> list[dict]:
    """Check all point-hours, including the end timestamp for hourly rain."""
    points = payload if isinstance(payload, list) else [payload]
    if point_count < 1 or len(points) != point_count:
        raise ValueError("Unexpected number of forecast points")
    start = issuance_utc(target_day)
    end = issuance_utc(target_day + timedelta(days=1))
    hours = int((end - start).total_seconds() // 3600)
    expected = [
        (start + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M")
        for hour in range(hours + 1)
    ]
    for point in points:
        if not isinstance(point, dict) or point.get("utc_offset_seconds") != 0:
            raise ValueError("Expected forecast timestamps in UTC")
        hourly = point.get("hourly")
        if not isinstance(hourly, dict):
            raise ValueError("Missing hourly forecast")
        stamps = hourly.get("time")
        if not isinstance(stamps, list) or not all(isinstance(t, str) for t in stamps):
            raise ValueError("Invalid forecast timestamps")
        positions = {stamp: index for index, stamp in enumerate(stamps)}
        if len(positions) != len(stamps):
            raise ValueError("Duplicate forecast timestamps")
        for variable in VARIABLES:
            series = hourly.get(variable)
            if not isinstance(series, list) or len(series) != len(stamps):
                raise ValueError(f"Missing or invalid {variable} series")
            # Open-Meteo's precipitation value ends at the stated timestamp.
            interval = expected[1:] if variable == "precipitation" else expected[:-1]
            for stamp in interval:
                value = series[positions[stamp]] if stamp in positions else None
                if type(value) not in (int, float) or not isfinite(value):
                    raise ValueError(f"Incomplete forecast: {variable} at {stamp}")
    return points


def select_ifs_run(
    target_day: date,
    *,
    availability: Mapping[datetime, datetime],
    load_run: Callable[[datetime], object],
    point_count: int,
) -> IFSSelection:
    """Try D−1 runs in order. Availability must come from the chosen evidence source."""
    cutoff = issuance_utc(target_day)
    rejected = {}
    for hour in IFS_HOURS:
        reference = datetime.combine(
            target_day - timedelta(days=1), time(hour), timezone.utc
        )
        available = availability.get(reference)
        if available is None or available.utcoffset() is None:
            rejected[hour] = "availability_unknown"
            continue
        if not reference <= available <= cutoff - PUBLICATION_MARGIN:
            rejected[hour] = "availability_outside_cutoff"
            continue
        try:
            points = validate_ifs_points(load_run(reference), target_day, point_count)
        except OSError:
            rejected[hour] = "forecast_unavailable"
        except ValueError as error:
            rejected[hour] = str(error)
        else:
            return IFSSelection(reference, available, points, rejected)
    return IFSSelection(None, None, [], rejected)
