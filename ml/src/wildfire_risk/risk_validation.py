"""Check the risk levels against past VIIRS detections, with rules fixed in advance.

The rules are in GALICIA_RISK_PLAN.md, phase R4. The figures check the index. They are
not fire probabilities.
"""

from argparse import ArgumentParser
from datetime import date
import json
from pathlib import Path
from time import monotonic, sleep

import numpy as np
import pandas as pd

from .fire_weather import danger_level, run_series
from .h3_grid import build_h3_grid, load_geojson_boundary
from .noon_weather import fetch, forecast_url, noon_weather
from .risk_level import LEVEL_NAMES, load_vegetation, risk_level


FIRST_WEATHER_DAY = date(2023, 10, 1)  # Six months before the first label.
LAST_DAY = date(2025, 12, 31)
YEARS = (2024, 2025)
SUMMER = (6, 7, 8, 9)
HIGH = LEVEL_NAMES.index("high")
MINIMUM_LIFT = 1.5
FLAGGED_SHARE = 0.10
# Sixteen cells for this period cost about 380 of the 600 free calls per minute.
CELLS_PER_REQUEST = 16
SECONDS_BETWEEN_REQUESTS = 62


def download(cells, folder: Path) -> list:
    """Return noon weather for all cells, reusing batches already on disk."""
    folder.mkdir(parents=True, exist_ok=True)
    series, last_request = [], None
    for start in range(0, len(cells), CELLS_PER_REQUEST):
        batch = cells[start:start + CELLS_PER_REQUEST]
        path = folder / f"{FIRST_WEATHER_DAY}-{LAST_DAY}-{start:03}.json"
        if path.exists():
            points = json.loads(path.read_text(encoding="utf-8"))
        else:
            if last_request is not None:
                sleep(max(0.0, last_request + SECONDS_BETWEEN_REQUESTS - monotonic()))
            last_request = monotonic()
            points, cost = fetch(forecast_url(batch, FIRST_WEATHER_DAY, LAST_DAY))
            print(f"cells {start}-{start + len(batch) - 1}: quota cost {cost}", flush=True)
        if len(points) != len(batch):
            raise ValueError("Unexpected number of weather points")
        rows = [noon_weather(point, cell, FIRST_WEATHER_DAY, LAST_DAY)
                for point, cell in zip(points, batch, strict=True)]
        if not path.exists():
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(points), encoding="utf-8")
            temporary.replace(path)
        series.extend(rows)
    return series


def level_table(series, steps) -> pd.DataFrame:
    rows = []
    for noon_rows in series:
        cell = noon_rows[0].h3_cell
        for day, weather in run_series(noon_rows):
            rows.append((cell, day, weather.fwi, LEVEL_NAMES.index(danger_level(weather.fwi)),
                         LEVEL_NAMES.index(risk_level(weather.fwi, steps[cell]))))
    return pd.DataFrame(rows, columns=["h3_cell", "target_date", "fwi", "fwi_level", "risk_level"])


def high_level_lift(frame: pd.DataFrame, level: str) -> dict:
    """Compare detections at high levels with the time spent at those levels."""
    high = frame[level] >= HIGH
    positives = frame["label_detection"] == 1
    time_share = float(high.mean())
    detection_share = float(high[positives].mean()) if positives.any() else None
    return {
        "cell_days": len(frame), "detection_cell_days": int(positives.sum()),
        "time_share_high": time_share, "detection_share_high": detection_share,
        "lift": detection_share / time_share if time_share and detection_share is not None else None,
    }


def flag_top(frame: pd.DataFrame, level: str, *, daily: bool) -> pd.Series:
    """Flag the same number of cell-days for either level. FWI and cell id break ties."""
    ordered = frame.sort_values([level, "fwi", "h3_cell", "target_date"],
                                ascending=[False, False, True, True])
    if daily:
        groups = ordered.groupby("target_date", sort=False)
        rank, size = groups.cumcount(), groups["h3_cell"].transform("size")
    else:
        rank, size = pd.Series(np.arange(len(ordered)), index=ordered.index), len(ordered)
    return (rank < np.ceil(FLAGGED_SHARE * size)).reindex(frame.index)


def compare_vegetation(frame: pd.DataFrame, *, daily: bool, samples=2000, seed=20270101) -> dict:
    """Difference in detections captured, with an interval from resampled weeks."""
    positives = (frame["label_detection"] == 1).to_numpy()
    plain = flag_top(frame, "fwi_level", daily=daily).to_numpy() & positives
    adjusted = flag_top(frame, "risk_level", daily=daily).to_numpy() & positives
    week = pd.to_datetime(frame["target_date"]).dt.to_period("W").astype(str)
    weekly = pd.DataFrame({"week": week.to_numpy(), "positives": positives, "plain": plain,
                           "adjusted": adjusted}).groupby("week").sum().to_numpy(dtype=float)
    picks = np.random.default_rng(seed).integers(0, len(weekly), (samples, len(weekly)))
    totals = weekly[picks].sum(axis=1)
    totals = totals[totals[:, 0] > 0]
    low, high = np.percentile((totals[:, 2] - totals[:, 1]) / totals[:, 0], [2.5, 97.5])
    count = int(positives.sum())
    return {"fwi_captured": int(plain.sum()) / count, "with_vegetation_captured": int(adjusted.sum()) / count,
            "difference_interval_95": [float(low), float(high)]}


def evaluate(frame: pd.DataFrame) -> dict:
    """Apply the agreed rules to both years."""
    frame = frame.reset_index(drop=True)
    dates = pd.to_datetime(frame["target_date"])
    report: dict = {"years": {}}
    for year in YEARS:
        part = frame[dates.dt.year == year]
        months = pd.to_datetime(part["target_date"]).dt.month
        summer = part[months.isin(SUMMER)]
        report["years"][str(year)] = {
            "first_day": str(part["target_date"].min()), "last_day": str(part["target_date"].max()),
            **{name: {level: high_level_lift(subset, level) for level in ("fwi_level", "risk_level")}
               for name, subset in (("all", part), ("summer", summer), ("rest", part.drop(summer.index)))},
            "by_level": [
                {"level": LEVEL_NAMES[index],
                 "fwi_cell_days": int((part["fwi_level"] == index).sum()),
                 "fwi_detections": int(part.loc[part["fwi_level"] == index, "label_detection"].sum()),
                 "risk_cell_days": int((part["risk_level"] == index).sum()),
                 "risk_detections": int(part.loc[part["risk_level"] == index, "label_detection"].sum())}
                for index in range(len(LEVEL_NAMES))
            ],
            "top_of_year": compare_vegetation(part, daily=False),
            "top_of_each_day": compare_vegetation(part, daily=True),
        }
    both = {"top_of_year": compare_pooled(frame, dates, daily=False),
            "top_of_each_day": compare_pooled(frame, dates, daily=True)}
    years = report["years"].values()
    report["both_years"] = both
    report["fwi_passes"] = all((item["all"]["fwi_level"]["lift"] or 0) >= MINIMUM_LIFT for item in years)
    report["vegetation_passes"] = (
        all(item["top_of_year"]["with_vegetation_captured"] > item["top_of_year"]["fwi_captured"]
            and item["top_of_each_day"]["with_vegetation_captured"] >= item["top_of_each_day"]["fwi_captured"]
            for item in years)
        and both["top_of_year"]["difference_interval_95"][0] > 0
    )
    return report


def compare_pooled(frame, dates, *, daily):
    return compare_vegetation(frame[dates.dt.year.isin(YEARS)], daily=daily)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("boundary", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("vegetation", type=Path)
    parser.add_argument("weather_folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download-only", action="store_true")
    args = parser.parse_args()
    cells = build_h3_grid(load_geojson_boundary(args.boundary), resolution=5)
    series = download(cells, args.weather_folder)
    if args.download_only:
        return
    levels = level_table(series, load_vegetation(args.vegetation))
    labels = pd.read_parquet(args.labels)
    labels = labels[labels["label_status"] == "available"][["h3_cell", "target_date", "label_detection"]]
    labels["target_date"] = pd.to_datetime(labels["target_date"]).dt.date
    frame = labels.merge(levels, on=["h3_cell", "target_date"], validate="one_to_one")
    if len(frame) != len(labels):
        raise ValueError("Some labelled days have no weather")
    report = evaluate(frame)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1, allow_nan=False), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
