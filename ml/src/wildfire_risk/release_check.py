"""Check the exact Galicia weather artifact before packing a preview release."""

from argparse import ArgumentParser
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from shapely.geometry import shape

from .boundary_source import load_boundary_source, validate_boundary_file
from .h3_grid import build_h3_grid, load_geojson_boundary
from .weather_capture import issuance_utc
from .weather_forecasts import IFS_HOURS, PUBLICATION_MARGIN

MAX_ARTIFACT_BYTES = 2_000_000


def load_object(path):
    with path.open("rb") as source:
        payload = source.read(MAX_ARTIFACT_BYTES + 1)
    if len(payload) > MAX_ARTIFACT_BYTES:
        raise ValueError(f"{path.name} exceeds the artifact size limit")
    document = json.loads(payload)
    if not isinstance(document, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return document, sha256(payload).hexdigest()


def utc_timestamp(document, field):
    stamp = datetime.fromisoformat(document[field])
    if stamp.utcoffset() != timedelta(0):
        raise ValueError(f"{field} must have UTC timezone information")
    return stamp.astimezone(timezone.utc)


def validate_preview(document, day, expected):
    if (document.get("type"), document.get("mode"), document.get("forecast_scope")) != (
        "FeatureCollection", "prospective_experimental", "weather_only",
    ):
        raise ValueError("This release check accepts a weather-only preview")
    if document.get("target_date") != day.isoformat():
        raise ValueError("Artifact target date does not match the requested date")

    run = utc_timestamp(document, "forecast_run_utc")
    received = utc_timestamp(document, "metadata_available_at_utc")
    generated = utc_timestamp(document, "generated_at")
    prior = day - timedelta(days=1)
    if (run.date() != prior or run.hour not in IFS_HOURS or run.time() !=
            datetime(run.year, run.month, run.day, run.hour).time() or
            not run <= received <= min(generated, issuance_utc(day) - PUBLICATION_MARGIN)):
        raise ValueError("Forecast run lacked qualifying availability evidence")

    seen = set()
    for feature in document["features"]:
        properties = feature["properties"]
        cell = properties["h3_cell"]
        if feature.get("type") != "Feature" or cell in seen or cell not in expected:
            raise ValueError("Unexpected or duplicate cell")
        if not shape(feature["geometry"]).equals_exact(expected[cell], tolerance=1e-10):
            raise ValueError(f"Geometry differs from the pinned grid for {cell}")
        if "probability" in properties:
            raise ValueError("A weather-only release cannot contain probabilities")
        for field in ("temperature_max", "humidity_min", "wind_max", "rain_sum"):
            value = properties[field]
            if type(value) not in (int, float) or not isfinite(value):
                raise ValueError(f"Invalid {field}")
            if field == "humidity_min" and not 0 <= value <= 100:
                raise ValueError("Humidity is outside 0–100 percent")
            if field in {"wind_max", "rain_sum"} and value < 0:
                raise ValueError(f"Negative {field}")
        seen.add(cell)
    if not expected or seen != expected.keys():
        raise ValueError("Preview does not cover the complete grid")
    return len(seen)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--winter-report", type=Path, required=True)
    args = parser.parse_args()
    try:
        boundary = validate_boundary_file(args.boundary, load_boundary_source(args.sources))
        grid = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
        artifact, digest = load_object(args.artifact)
        winter, winter_digest = load_object(args.winter_report)
        if winter.get("mode") != "retrospective_winter_holdout":
            raise ValueError("Winter evidence must be the held-out evaluation report")
        count = validate_preview(
            artifact, args.day, {cell.h3_cell: cell.clipped_geometry for cell in grid},
        )
        result = {
            "target_date": args.day.isoformat(), "scope": "weather_only",
            "preview_checks": "passed", "cells": count,
            "artifact_sha256": digest, "boundary_sha256": boundary["sha256"],
            "winter_report_sha256": winter_digest,
            "winter_positive_cell_days": winter["coverage"]["winter_test"]["positive_cell_days"],
            "observations_model": winter["observations_model"]["status"],
        }
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Release check failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
