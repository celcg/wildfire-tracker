"""Find review candidates from detections available at an explicit cutoff."""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from itertools import product
from math import floor, hypot
from pathlib import Path

import pandas as pd
from pyproj import Transformer

from .industrial import REVIEW_COLUMNS


RADII_METRES = (500, 1000)
TIMEZONE = "Europe/Madrid"
REQUIRED_COLUMNS = (
    "detection_id", "latitude", "longitude", "observed_at_utc", "available_at"
)
RESULT_COLUMNS = (
    "site_id", "radius_m", "center_detection_id", "latitude", "longitude",
    "fixed_at", "as_of", "max_days_in_30", "max_consecutive_months",
    "persistent_candidate", "recurrent_candidate", "detection_ids",
)
TO_METRES = Transformer.from_crs("EPSG:4326", "EPSG:25829", always_xy=True)


def _utc(value: object) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if pd.isna(timestamp) or timestamp.tzinfo is None:
        raise ValueError("Detection timestamps and cutoff must include a timezone")
    return timestamp.tz_convert("UTC")


def _recurrence(days: set[date]) -> tuple[int, int]:
    ordered_days = sorted(days)
    start = max_days = 0
    for end, day in enumerate(ordered_days):
        while (day - ordered_days[start]).days >= 30:
            start += 1
        max_days = max(max_days, end - start + 1)

    months = sorted({day.year * 12 + day.month for day in ordered_days})
    prior = None
    longest = length = 0
    for month in months:
        length = length + 1 if prior == month - 1 else 1
        longest = max(longest, length)
        prior = month
    return max_days, longest


def find_thermal_candidates(
    detections: pd.DataFrame, *, as_of: datetime
) -> pd.DataFrame:
    """Compare both radii with fixed centres, one assignment per detection/radius.

    The caller supplies normalized detections within the Galicia boundary.
    The first available detection anchors a new centre. Among existing centres
    within the radius, the nearest wins (earlier centre breaks a tie).
    """
    cutoff = _utc(as_of)
    if missing := set(REQUIRED_COLUMNS) - set(detections.columns):
        raise ValueError(f"Thermal detections are missing columns: {sorted(missing)}")
    points = detections.loc[:, list(REQUIRED_COLUMNS)].copy()
    ids = points["detection_id"]
    if not ids.map(lambda value: isinstance(value, str) and bool(value.strip())).all():
        raise ValueError("Detection IDs must be non-empty strings")
    if ids.duplicated().any():
        raise ValueError("Detection IDs must be unique")
    for column in ("observed_at_utc", "available_at"):
        points[column] = pd.to_datetime(points[column].map(_utc), utc=True)
    if (points["available_at"] < points["observed_at_utc"]).any():
        raise ValueError("A detection cannot be available before observation")
    points = points.loc[points["available_at"] <= cutoff].sort_values(
        ["available_at", "observed_at_utc", "detection_id"]
    )
    latitude = pd.to_numeric(points["latitude"], errors="coerce")
    longitude = pd.to_numeric(points["longitude"], errors="coerce")
    if not (latitude.between(41, 45) & longitude.between(-11, -5)).all():
        raise ValueError("Expected finite coordinates in the Galicia region")
    points["latitude"], points["longitude"] = latitude, longitude
    points["x"], points["y"] = TO_METRES.transform(
        longitude.to_numpy(dtype=float), latitude.to_numpy(dtype=float)
    )
    points["local_day"] = points["observed_at_utc"].dt.tz_convert(TIMEZONE).dt.date

    results = []
    for radius in RADII_METRES:
        sites = []
        buckets = defaultdict(list)
        for point in points.itertuples(index=False):
            bx, by = floor(point.x / radius), floor(point.y / radius)
            neighbours = (
                index
                for dx, dy in product((-1, 0, 1), repeat=2)
                for index in buckets.get((bx + dx, by + dy), ())
            )
            nearest = min(
                ((hypot(point.x - sites[i][0].x, point.y - sites[i][0].y), i)
                 for i in neighbours),
                default=None,
            )
            if nearest is None or nearest[0] > radius:
                index = len(sites)
                sites.append((point, set(), []))
                buckets[bx, by].append(index)
            else:
                index = nearest[1]
            _, days, members = sites[index]
            days.add(point.local_day)
            members.append(point.detection_id)

        for centre, days, members in sites:
            max_days, max_months = _recurrence(days)
            if max_days < 15 and max_months < 4:
                continue
            identity = sha256(centre.detection_id.encode("utf-8")).hexdigest()
            results.append((
                f"{radius}-{identity}", radius, centre.detection_id,
                centre.latitude, centre.longitude, centre.available_at, cutoff,
                max_days, max_months, max_days >= 15, max_months >= 4, members,
            ))
    return pd.DataFrame(results, columns=RESULT_COLUMNS)


def recurrence_exclusion_catalogue(candidates: pd.DataFrame) -> pd.DataFrame:
    """Exclude membership agreed by both radii until a radius is selected."""
    hits = {radius: {} for radius in RADII_METRES}
    for site in candidates.itertuples(index=False):
        for detection_id in site.detection_ids:
            hits[site.radius_m][detection_id] = (site.site_id, site.as_of)
    narrow, wide = (hits[radius] for radius in RADII_METRES)
    rows = [
        (key, "thermal_rule_excluded",
         f"recurrence-v1:{narrow[key][0]}+{wide[key][0]}",
         max(narrow[key][1], wide[key][1]))
        for key in sorted(narrow.keys() & wide.keys())
    ]
    return pd.DataFrame(rows, columns=REVIEW_COLUMNS)


def _write_parquet(frame: pd.DataFrame, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    try:
        frame.to_parquet(temporary, index=False)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("detections", type=Path, help="Normalized Galicia Parquet")
    parser.add_argument("output", type=Path, help="Candidate catalogue Parquet")
    parser.add_argument("--exclusions", type=Path, help="Automatic exclusion catalogue Parquet")
    parser.add_argument("--as-of", required=True, type=datetime.fromisoformat)
    args = parser.parse_args()
    paths = [path.resolve() for path in (args.detections, args.output, args.exclusions) if path]
    if len(set(paths)) != len(paths):
        parser.error("Input, candidates and exclusions must use different files")
    candidates = find_thermal_candidates(pd.read_parquet(args.detections), as_of=args.as_of)
    _write_parquet(candidates, args.output)
    print(f"{len(candidates)} candidates across both radius variants")
    if args.exclusions is not None:
        exclusions = recurrence_exclusion_catalogue(candidates)
        _write_parquet(exclusions, args.exclusions)
        print(f"{len(exclusions)} detections excluded by recurrence")


if __name__ == "__main__":
    main()
