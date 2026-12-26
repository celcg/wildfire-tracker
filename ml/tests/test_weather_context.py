from datetime import date, timedelta
import unittest

import pandas as pd

from wildfire_risk.weather_context import (
    BASE, D1_FEATURES, FORECAST_FEATURES, FOREST_FEATURES, RECENT_RAIN,
    VARIANTS, evaluate, forecast_rows, lag_features,
)


class WeatherContextTest(unittest.TestCase):
    def test_accumulation_only_uses_the_seven_previous_calendar_days(self):
        day = date(2025, 1, 8)
        readings = {
            day - timedelta(days=lag): [{name: lag for name in FORECAST_FEATURES}]
            for lag in range(9)
        }
        result = lag_features(readings, day, 0)
        self.assertEqual(result["d1_temperature_max"], 1)
        self.assertEqual(result[RECENT_RAIN], 28)

        del readings[day - timedelta(days=3)]
        self.assertIsNone(lag_features(readings, day, 0)[RECENT_RAIN])
        del readings[day - timedelta(days=1)]
        self.assertIsNone(lag_features(readings, day, 0))

    def test_every_variant_uses_the_same_covered_rows_in_each_scope(self):
        dates = [date(2024, 7, 1), date(2024, 9, 1), date(2025, 1, 1)]
        raw = pd.DataFrame([
            {"h3_cell": cell, "target_date": day, "label_detection": int(cell == "a"),
             **{field: 1.0 for field in BASE}}
            for day in dates for cell in ("a", "b", "unmapped")
        ])
        context = pd.DataFrame([
            {"h3_cell": cell, "target_date": day,
             **{field: 1.0 for field in [*D1_FEATURES, RECENT_RAIN]}}
            for day in dates for cell in ("a", "b", "unmapped")
        ])
        cover = pd.DataFrame([
            {"h3_cell": cell, "mapped_fraction": coverage, "woodland_or_shrub_fraction": 0.6,
             **{field: 0.3 for field in FOREST_FEATURES}}
            for cell, coverage in [("a", 1.0), ("b", 1.0), ("unmapped", 0.5)]
        ])
        result = evaluate(forecast_rows(raw), context, cover)
        self.assertEqual(result["matched_rows"], 6)
        for scope in result["scopes"].values():
            self.assertEqual(set(scope["models"]), set(VARIANTS))
            for model in scope["models"].values():
                self.assertEqual(model["train"]["rows"], 2)
                self.assertEqual(model["winter_test"]["rows"], 2)
