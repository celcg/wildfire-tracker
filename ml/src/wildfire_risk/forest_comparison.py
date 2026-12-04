"""Compare forecast regressions on identical rows with and without forest cover."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .historical_demo import FORECAST_FEATURES, SEASON_FEATURES, scores


FOREST_FEATURES = ["woodland_fraction", "shrubland_fraction"]
MIN_MAPPED = 0.95
PILOT_FOREST_FRACTION = 0.50


def compare(panel, cover):
    base = SEASON_FEATURES + FORECAST_FEATURES
    columns = ["h3_cell", "mapped_fraction", "woodland_or_shrub_fraction", *FOREST_FEATURES]
    cover = cover.reindex(columns=columns)
    if cover["h3_cell"].isna().any() or cover["h3_cell"].duplicated().any():
        raise ValueError("Forest cover must have one row per H3 cell")
    any_values = cover[columns[1:]].dropna(how="all")
    if ((any_values < 0) | (any_values > 1 + 1e-8)).any().any():
        raise ValueError("Forest fractions must be between zero and one")
    eligible = panel.dropna(subset=["label_detection", *base])
    joined = eligible.merge(cover, on="h3_cell", how="left", validate="many_to_one")
    usable = joined.dropna(subset=columns[1:])
    usable = usable.loc[usable["mapped_fraction"] >= MIN_MAPPED]
    forest = usable.loc[usable["woodland_or_shrub_fraction"] >= PILOT_FOREST_FRACTION]
    report = {
        "mode": "retrospective_exploratory",
        "minimum_mapped_fraction": MIN_MAPPED,
        "example_forest_scope_fraction": PILOT_FOREST_FRACTION,
        "total_cells": int(panel["h3_cell"].nunique()),
        "cells_with_usable_cover": int(usable["h3_cell"].nunique()),
        "forest_scope_cells": int(forest["h3_cell"].nunique()),
        "coverage_rows_excluded": int(len(eligible) - len(usable)),
        "scopes": {},
    }
    for name, scope in (("available_galicia", usable), ("example_forest_scope", forest)):
        train = scope[scope["split"] == "train"]
        counts = {
            split: {"rows": int(len(part)), "positives": int(part["label_detection"].sum())}
            for split, part in scope.groupby("split")
        }
        result = {"counts": counts, "models": {}}
        report["scopes"][name] = result
        if train["label_detection"].nunique() != 2 or set(counts) != {"train", "validation", "test"}:
            result["status"] = "insufficient_rows_or_training_classes"
            continue
        for variant, features in (("forecast", base), ("forecast_forest", base + FOREST_FEATURES)):
            model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
            model.fit(train[features], train["label_detection"].astype(int))
            result["models"][variant] = {
                split: scores(part, np.asarray(model.predict_proba(part[features]))[:, 1])
                for split, part in scope.groupby("split")
            }
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("panel", "cover", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = compare(pd.read_parquet(args.panel), pd.read_parquet(args.cover))
    result["input_sha256"] = {
        key: sha256(getattr(args, key).read_bytes()).hexdigest() for key in ("panel", "cover")
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
