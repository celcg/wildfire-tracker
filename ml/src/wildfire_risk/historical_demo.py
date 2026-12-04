"""Fit and export a local, explicitly retrospective Galicia forecast demo."""

from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
import json
from math import ceil, pi
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from shapely.geometry import mapping
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .h3_grid import assign_h3_cells, build_h3_grid, load_geojson_boundary
from .labels import build_label_panel


FORECAST_FEATURES = ["temperature_max", "humidity_min", "wind_max", "rain_sum"]
SEASON_FEATURES = ["season_sin", "season_cos"]
MODE = "retrospective_exploratory"


def season_features(day):
    elapsed = (day - date(day.year, 1, 1)).days
    year_length = (date(day.year + 1, 1, 1) - date(day.year, 1, 1)).days
    angle = 2 * pi * elapsed / year_length
    return np.sin(angle), np.cos(angle)


def scores(panel, probability):
    target = panel["label_detection"].astype(int).to_numpy()
    positives = int(target.sum())
    expected_top_hits = 0.0
    for positions in panel.groupby("target_date", sort=False).indices.values():
        day_probability = probability[positions]
        day_target = target[positions]
        budget = ceil(len(positions) / 10)
        edge = np.partition(day_probability, -budget)[-budget]
        above = day_probability > edge
        tied = day_probability == edge
        # Average over ties at the boundary, rather than favouring an H3 ID.
        expected_top_hits += int(day_target[above].sum())
        expected_top_hits += (budget - int(above.sum())) * float(day_target[tied].mean())
    return {
        "rows": len(panel), "positives": positives,
        "positive_days": int(panel.loc[target == 1, "target_date"].nunique()),
        "average_precision": float(average_precision_score(target, probability)) if positives else None,
        "brier": float(brier_score_loss(target, probability)),
        "recall_top10_per_day": expected_top_hits / positives if positives else None,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("boundary", "detections", "weather", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--validation-start", type=date.fromisoformat, required=True)
    parser.add_argument("--test-start", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    start, end = date(2024, 6, 1), args.end
    if not start < args.validation_start < args.test_start <= end <= date(2024, 9, 30):
        parser.error("Choose ordered splits within the June–September pilot")
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    geometry = {c.h3_cell: mapping(c.clipped_geometry) for c in cells}
    detections = assign_h3_cells(pd.read_parquet(args.detections), resolution=5)
    detections["target_date"] = pd.to_datetime(
        detections["observed_at_utc"], utc=True,
    ).dt.tz_convert("Europe/Madrid").dt.date
    in_range = detections["target_date"].between(start, end)
    detections = detections.loc[in_range]
    # The source downloads were cut at midnight UTC. The first local date
    # therefore lacks its first two hours and must not become a negative.
    labels = build_label_panel(
        detections, h3_cells=geometry, start_date=start, end_date=end,
        accepted_confidence=frozenset({"nominal", "high"}), excluded_dates=[start],
    )
    forecast = pd.read_parquet(args.weather)
    forecast["target_date"] = pd.to_datetime(forecast["target_date"]).dt.date
    forecast = forecast.loc[forecast["target_date"].between(start, end)]
    panel = labels.merge(forecast, on=["target_date", "h3_cell"],
                         how="left", validate="one_to_one")
    panel[SEASON_FEATURES] = list(panel["target_date"].map(season_features))
    panel["split"] = np.select(
        [panel["target_date"] < args.validation_start, panel["target_date"] < args.test_start],
        ["train", "validation"], default="test",
    )
    usable = panel.dropna(subset=["label_detection", *FORECAST_FEATURES])
    train = usable.loc[usable["split"] == "train"]
    if train["label_detection"].nunique() != 2 or usable["split"].nunique() != 3:
        raise ValueError("The demo needs both train classes and three nonempty time splits")

    args.output.mkdir(parents=True, exist_ok=True)
    predictions = {}
    models = {}
    report = {
        "mode": MODE, "target": "VIIRS detection after retrospective recurrence filtering",
        "period": [start.isoformat(), end.isoformat()],
        "validation_start": args.validation_start.isoformat(),
        "test_start": args.test_start.isoformat(),
        "feature_scope": "forecast_and_calendar_only",
        "inputs_sha256": {name: sha256(getattr(args, name).read_bytes()).hexdigest()
                          for name in ("boundary", "detections", "weather")},
        "panel_rows": len(panel), "eligible_rows": len(usable), "splits": {},
        "limitations": [
            "Forecast issue-time availability was not verified for 2024.",
            "Recurrence exclusions were identified retrospectively.",
            "Weather is approximated by the nearest of 12 representative points.",
            "No previous-day observations or forest variables are included.",
        ],
    }
    for name, features in (("seasonal", SEASON_FEATURES),
                           ("logistic", SEASON_FEATURES + FORECAST_FEATURES)):
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        model.fit(train[features], train["label_detection"].astype(int))
        models[name] = model
        report["splits"][name] = {}
        for split in ("train", "validation", "test"):
            part = usable.loc[usable["split"] == split]
            probability = model.predict_proba(part[features])[:, 1]
            report["splits"][name][split] = scores(part, probability)
            if split == "test":
                predictions[name] = probability

    panel.to_parquet(args.output / "panel.parquet", index=False)
    joblib.dump(models, args.output / "models.joblib")
    dates = []
    test = usable.loc[usable["split"] == "test"].assign(probability=predictions["logistic"])
    for day, part in test.groupby("target_date"):
        dates.append(day.isoformat())
        features = [
            {"type": "Feature", "geometry": geometry[row.h3_cell], "properties": {
                "h3_cell": row.h3_cell, "probability": float(row.probability)}}
            for row in part.itertuples(index=False)
        ]
        document = {"type": "FeatureCollection", "mode": MODE,
                    "target_date": day.isoformat(), "features": features}
        (args.output / f"{day}.geojson").write_text(json.dumps(document, allow_nan=False))
    (args.output / "historical-index.json").write_text(json.dumps({"mode": MODE, "dates": dates}))
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
