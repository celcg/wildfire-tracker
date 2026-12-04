"""Export historical Galicia indicators from normalized, deduplicated VIIRS data."""

from argparse import ArgumentParser
from datetime import date
import json
from pathlib import Path
from statistics import mean

import pandas as pd
from shapely import intersects_xy, union_all
from shapely.geometry import shape

from incident_clustering import group_fires

PROVINCES = {
    "ES111": "A Coruña", "ES112": "Lugo",
    "ES113": "Ourense", "ES114": "Pontevedra",
}


def load_provinces(directory):
    boundaries = {}
    for code, name in PROVINCES.items():
        path = directory / f"{code}-region-01m-4326-2024.geojson"
        features = json.loads(path.read_bytes())["features"]
        geometries = [
            shape(feature["geometry"]) for feature in features
            if feature["properties"]["NUTS_ID"] == code
        ]
        if not geometries:
            raise ValueError(f"Missing province geometry: {code}")
        boundaries[name] = union_all(geometries)
    return boundaries


def summarize(frame, start, end):
    selected = frame.loc[frame["day"].between(start, end)]
    timestamps = selected["observed_at"]
    clusters = group_fires(selected.rename(columns={"frp_mw": "frp"}).assign(
        acq_date=timestamps.dt.strftime("%Y-%m-%d"),
        acq_time=timestamps.dt.strftime("%H%M"),
    ))
    # A single timestamp has no observed duration, even with multiple pixels.
    spans = [cluster.duration_hours for cluster in clusters
             if cluster.last_detected_at > cluster.first_detected_at]
    dates = pd.date_range(start, end).date
    counts = selected["day"].value_counts()
    provinces = selected["province"].value_counts()
    return {
        "start": start.isoformat(), "end": end.isoformat(),
        "detections": len(selected), "clusters": len(clusters),
        "detections_per_day": round(len(selected) / len(dates), 2),
        "mean_span_hours": round(mean(spans), 2) if spans else None,
        "clusters_with_span": len(spans),
        "daily": [{"date": day.isoformat(), "detections": int(counts.get(day, 0))}
                  for day in dates],
        "provinces": [{"name": name, "detections": int(provinces.get(name, 0))}
                      for name in (*PROVINCES.values(), "Sin asignar")],
    }


def build_activity(frame, boundaries, start, end):
    if start > end:
        raise ValueError("Activity coverage starts after it ends")
    accepted = frame.loc[frame["confidence"].isin({"nominal", "high"})].copy()
    accepted["observed_at"] = pd.to_datetime(accepted["observed_at_utc"], utc=True)
    accepted["day"] = accepted["observed_at"].dt.tz_convert("Europe/Madrid").dt.date
    accepted["province"] = "Sin asignar"
    for name, boundary in boundaries.items():
        inside = intersects_xy(boundary, accepted["longitude"], accepted["latitude"])
        accepted.loc[inside & accepted["province"].eq("Sin asignar"), "province"] = name

    months = pd.period_range(start, end, freq="M")
    periods = [
        {"id": "all", **summarize(accepted, start, end)},
        *({"id": str(month), **summarize(
            accepted, max(start, month.start_time.date()), min(end, month.end_time.date())
        )} for month in months),
    ]
    days = {}
    for day in pd.date_range(start, end).date:
        summary = summarize(accepted, day, day)
        summary.pop("daily")
        days[day.isoformat()] = summary
    return {"periods": periods, "days": days}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("detections", type=Path)
    parser.add_argument("provinces", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    activity = build_activity(pd.read_parquet(args.detections), load_provinces(args.provinces),
                              args.start, args.end)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(activity, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
