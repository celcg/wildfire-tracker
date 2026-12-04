"""Join retrospective labels, archived forecasts and forest cover for an offline comparison."""

from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .forest_comparison import compare
from .historical_demo import FORECAST_FEATURES, SEASON_FEATURES, scores, season_features


KEY = ["h3_cell", "target_date"]


def build_panel(labels, forecasts, *, validation_start, test_start):
    labels = labels.copy()
    forecasts = forecasts.copy()
    for frame in (labels, forecasts):
        frame["target_date"] = pd.to_datetime(frame["target_date"]).dt.date
        if frame.duplicated(KEY).any() or frame[KEY].isna().any().any():
            raise ValueError("Expected one row per cell and target date")
    panel = labels.merge(forecasts, on=KEY, how="left", validate="one_to_one")
    panel[SEASON_FEATURES] = list(panel["target_date"].map(season_features))
    panel["split"] = np.select(
        [panel["target_date"] < validation_start, panel["target_date"] < test_start],
        ["train", "validation"], default="test",
    )
    panel["forecast_available"] = panel[FORECAST_FEATURES].notna().all(axis=1)
    return panel


def evaluate(panel, forest):
    eligible = panel.loc[panel["forecast_available"] & panel["label_detection"].notna()]
    train = eligible.loc[eligible["split"] == "train"]
    result = {"mode": "retrospective_exploratory", "by_month": {}, "models": {}}
    for month, part in panel.groupby(pd.to_datetime(panel.target_date).dt.strftime("%Y-%m")):
        matched = part.loc[part["forecast_available"] & part["label_detection"].notna()]
        result["by_month"][month] = {
            "matched_dates": int(matched.target_date.nunique()),
            "matched_positive_days": int(matched.loc[matched.label_detection == 1, "target_date"].nunique()),
            "matched_positive_cell_days": int(matched.label_detection.sum()),
            "labelled_dates": int(part.loc[part.label_detection.notna(), "target_date"].nunique()),
        }
    if train["label_detection"].nunique() != 2 or eligible["split"].nunique() != 3:
        result["status"] = "insufficient_rows_or_training_classes"
        return result
    for name, features in (("seasonal", SEASON_FEATURES),
                           ("forecast", SEASON_FEATURES + FORECAST_FEATURES)):
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        model.fit(train[features], train["label_detection"].astype(int))
        result["models"][name] = {
            split: scores(part, model.predict_proba(part[features])[:, 1])
            for split, part in eligible.groupby("split")
        }
    result["forest_comparison"] = compare(panel, forest)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("labels", "forest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("forecasts", nargs="+", type=Path)
    parser.add_argument("--validation-start", type=date.fromisoformat, required=True)
    parser.add_argument("--test-start", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    if args.validation_start >= args.test_start:
        parser.error("Validation must precede the test period")
    panel = build_panel(
        pd.read_parquet(args.labels),
        pd.concat([pd.read_parquet(path) for path in args.forecasts], ignore_index=True),
        validation_start=args.validation_start, test_start=args.test_start,
    )
    report = evaluate(panel, pd.read_parquet(args.forest))
    report.update(
        validation_start=args.validation_start.isoformat(),
        test_start=args.test_start.isoformat(),
        input_sha256={str(path): sha256(path.read_bytes()).hexdigest()
                      for path in (args.labels, args.forest, *args.forecasts)},
        limits=["Retrospective recurrence exclusions, not evidence available at issuance.",
                "Historical IFS publication timing and previous-day observations are unverified.",
                "Forecasts are matched only on complete point-days."],
    )
    args.output.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(args.output / "panel.parquet", index=False)
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps({key: report[key] for key in ("by_month", "models")}, indent=2))


if __name__ == "__main__":
    main()
