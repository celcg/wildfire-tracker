"""Compare forecast, recent weather and forest cover on identical held-out rows."""
from argparse import ArgumentParser
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .demo_forecast_inputs import pilot_points, summarize_point
from .expanded_evaluation import KEY
from .forest_comparison import FOREST_FEATURES, MIN_MAPPED, PILOT_FOREST_FRACTION
from .h3_grid import build_h3_grid, load_geojson_boundary
from .historical_demo import FORECAST_FEATURES, SEASON_FEATURES, scores
from .prospective_demo import fetch_json, write_json
from .weather_client import OPEN_METEO_ARCHIVE_API
from .weather_forecasts import VARIABLES, validate_ifs_points


D1_FEATURES = [f"d1_{field}" for field in FORECAST_FEATURES]
RECENT_RAIN = "precipitation_last_7_days_mm"
BASE = SEASON_FEATURES + FORECAST_FEATURES
VARIANTS = {
    "seasonal": SEASON_FEATURES,
    "forecast_calendar": BASE,
    "forecast_no_calendar": FORECAST_FEATURES,
    "all_features_no_calendar": FORECAST_FEATURES + D1_FEATURES + [RECENT_RAIN] + FOREST_FEATURES,
    "plus_previous_day": BASE + D1_FEATURES,
    "plus_previous_day_and_7d_precipitation": BASE + D1_FEATURES + [RECENT_RAIN],
    "plus_forest": BASE + FOREST_FEATURES,
    "all_features": BASE + D1_FEATURES + [RECENT_RAIN] + FOREST_FEATURES,
}
SPLITS = {
    "train": (date(2024, 6, 1), date(2024, 8, 31)),
    "validation": (date(2024, 9, 1), date(2024, 9, 30)),
    "winter_test": (date(2024, 12, 1), date(2025, 2, 28)),
    "spring_test": (date(2025, 3, 1), date(2025, 4, 30)),
    "summer_test": (date(2025, 7, 1), date(2025, 9, 30)),
}
DELTAS = [timedelta(days=n) for n in range(1, 8)]
HOURLY_UNITS = dict(zip(VARIABLES, ["°C", "%", "m/s", "mm"], strict=True))


def lag_features(daily, day, point):
    yesterday = daily.get(day - DELTAS[0])
    if yesterday is None:
        return None
    values = {f"d1_{field}": yesterday[point][field] for field in FORECAST_FEATURES}
    preceding = [daily.get(day - delta) for delta in DELTAS]
    values[RECENT_RAIN] = (
        sum(part[point]["rain_sum"] for part in preceding)
        if all(part is not None for part in preceding)
        else None
    )
    return values


def reanalysis_context(days, cells, cache):
    samples, nearest = pilot_points(cells)
    records, manifest, missing = [], [], set()
    for month, dates in pd.Series(days, dtype="datetime64[ns]").groupby(
        pd.DatetimeIndex(days).to_period("M")
    ):
        targets = dates.dt.date.tolist()
        # One extra UTC date before the local interval, including DST changes.
        start, end = min(targets) - timedelta(days=8), max(targets) - timedelta(days=1)
        parameters = dict(
            latitude=",".join(f"{p.weather_latitude:.6f}" for p in samples),
            longitude=",".join(f"{p.weather_longitude:.6f}" for p in samples),
            start_date=start.isoformat(), end_date=end.isoformat(),
            models="era5_seamless", timezone="GMT", wind_speed_unit="ms",
            hourly=",".join(VARIABLES),
        )
        url = f"{OPEN_METEO_ARCHIVE_API}?{urlencode(parameters)}"
        path = cache / f"{month}-{sha256(url.encode()).hexdigest()[:12]}.json"
        if path.exists():
            payload = json.loads(path.read_bytes())
        else:
            payload, _ = fetch_json(url)
            write_json(path, payload)
        points = payload if isinstance(payload, list) else [payload]
        if len(points) != len(samples) or any(
            not isinstance(point, dict) or any(
                point.get("hourly_units", {}).get(field) != unit
                for field, unit in HOURLY_UNITS.items()
            )
            for point in points
        ):
            raise ValueError(f"Unexpected reanalysis coverage or units for {month}")

        daily = {}
        for day in sorted({target - delta for target in targets for delta in DELTAS}):
            try:
                validated = validate_ifs_points(points, day, len(samples))
            except ValueError:
                missing.add(day.isoformat())
                continue
            daily[day] = [summarize_point(point, day) for point in validated]
        for target in targets:
            for cell, point in zip(cells, nearest, strict=True):
                values = lag_features(daily, target, point)
                if values is not None:
                    records.append({"target_date": target, "h3_cell": cell.h3_cell, **values})
        manifest.append({"url": url, "file": path.name, "sha256": sha256(path.read_bytes()).hexdigest()})
        print(f"{month}: {len(targets)} target dates", flush=True)
    return pd.DataFrame(records, columns=[*KEY, *D1_FEATURES, RECENT_RAIN]), manifest, sorted(missing)


def forecast_rows(panel):
    panel = panel.copy()
    panel["target_date"] = pd.to_datetime(panel["target_date"]).dt.date
    if panel[KEY].isna().any().any() or panel.duplicated(KEY).any():
        raise ValueError("Expected one row per cell and target date")
    windows = [
        panel.loc[panel.target_date.between(start, end)].assign(evaluation_split=name)
        for name, (start, end) in SPLITS.items()
    ]
    return pd.concat(windows, ignore_index=True).dropna(subset=["label_detection", *BASE])


def evaluate(panel, context, cover):
    columns = ["h3_cell", "mapped_fraction", "woodland_or_shrub_fraction", *FOREST_FEATURES]
    fractions = cover[columns[1:]]
    if ((fractions < 0) | (fractions > 1 + 1e-8)).any().any():
        raise ValueError("Forest fractions must be between zero and one")
    joined = (panel.merge(context, on=KEY, how="left", validate="one_to_one")
              .merge(cover[columns], on="h3_cell", how="left", validate="many_to_one"))
    matched = joined.dropna(subset=[*columns[1:], *D1_FEATURES, RECENT_RAIN])
    matched = matched.loc[matched.mapped_fraction >= MIN_MAPPED]
    scopes = {
        "galicia_with_mapped_cover": matched,
        "forest_scope": matched.loc[matched.woodland_or_shrub_fraction >= PILOT_FOREST_FRACTION],
    }
    report = {"forecast_rows": len(panel), "matched_rows": len(matched),
              "minimum_mapped_fraction": MIN_MAPPED, "forest_scope_fraction": PILOT_FOREST_FRACTION,
              "variants": VARIANTS, "scopes": {}}
    for scope, rows in scopes.items():
        parts = {name: rows.loc[rows.evaluation_split == name] for name in SPLITS}
        train = parts["train"]
        result = {
            "cells": int(rows.h3_cell.nunique()),
            "coverage": {name: {"days": int(part.target_date.nunique()), "rows": len(part),
                                 "positive_cell_days": int(part.label_detection.sum())}
                         for name, part in parts.items()},
            "models": {},
        }
        report["scopes"][scope] = result
        if train.label_detection.nunique() != 2:
            result["status"] = "insufficient_training_classes"
            continue
        for variant, features in VARIANTS.items():
            model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
            model.fit(train[features], train.label_detection.astype(int))
            result["models"][variant] = {
                name: scores(part, model.predict_proba(part[features])[:, 1])
                for name, part in parts.items() if not part.empty
            }
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("panel", "cover", "boundary", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    panel = forecast_rows(pd.read_parquet(args.panel))
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    if {cell.h3_cell for cell in cells} != set(panel.h3_cell):
        raise ValueError("The forecast panel does not match the Galicia H3 grid")
    cache = args.output / "era5-seamless"
    cache.mkdir(parents=True, exist_ok=True)
    context, sources, missing = reanalysis_context(sorted(set(panel.target_date)), cells, cache)
    report = evaluate(panel, context, pd.read_parquet(args.cover))
    report.update(
        mode="retrospective_reanalysis_only",
        ready_for_operational_inference=False,
        observation_model_status="blocked_missing_historical_as_issued_station_observations",
        windows={name: [str(day) for day in limits] for name, limits in SPLITS.items()},
        inputs={name: sha256(getattr(args, name).read_bytes()).hexdigest()
                for name in ("panel", "cover", "boundary")},
        archive={"model": "ERA5-Seamless", "sampling_points": len(pilot_points(cells)[0]),
                 "sources": sources, "incomplete_days": missing},
        limitations=[
            "D-1 and seven prior local days use retrospective reanalysis, not observations available at issuance.",
            "Archived IFS forecasts lack historical availability evidence for every run.",
            "Thermal detections use retrospectively filtered VIIRS labels, not confirmed wildfire incidents.",
            "The same rows are used across model variants within each scope. Scope metrics cover different areas.",
            "The experiment does not authorize or produce any published detection probabilities.",
        ],
    )
    context.to_parquet(args.output / "weather-context.parquet", index=False)
    write_json(args.output / "metrics.json", report)
    print(f"{report['matched_rows']} of {report['forecast_rows']} forecast rows matched", flush=True)


if __name__ == "__main__":
    main()
