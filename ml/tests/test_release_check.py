from copy import deepcopy
from datetime import date
import unittest

from shapely.geometry import box, mapping

from wildfire_risk.release_check import validate_preview


class ReleaseCheckTest(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 8)
        self.grid = {"cell": box(-9, 42, -8, 43)}
        self.artifact = {
            "type": "FeatureCollection", "mode": "prospective_experimental",
            "forecast_scope": "weather_only", "target_date": self.day.isoformat(),
            "forecast_run_utc": "2026-12-07T06:00:00+00:00",
            "metadata_available_at_utc": "2026-12-07T10:00:00+00:00",
            "generated_at": "2026-12-07T17:00:00+00:00",
            "features": [{
                "type": "Feature", "geometry": mapping(self.grid["cell"]),
                "properties": {"h3_cell": "cell", "temperature_max": 15,
                               "humidity_min": 60, "wind_max": 7, "rain_sum": 0},
            }],
        }

    def test_weather_only_requires_exact_complete_grid(self):
        self.assertEqual(validate_preview(self.artifact, self.day, self.grid), 1)
        self.artifact["features"].append(deepcopy(self.artifact["features"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate cell"):
            validate_preview(self.artifact, self.day, self.grid)

    def test_refuses_unvalidated_probability_and_late_runs(self):
        self.artifact["features"][0]["properties"]["probability"] = 0.1
        with self.assertRaisesRegex(ValueError, "cannot contain probabilities"):
            validate_preview(self.artifact, self.day, self.grid)
        self.artifact["features"][0]["properties"].pop("probability")
        self.artifact["metadata_available_at_utc"] = "2026-12-07T22:55:00+00:00"
        self.artifact["generated_at"] = "2026-12-07T22:59:00+00:00"
        with self.assertRaisesRegex(ValueError, "availability evidence"):
            validate_preview(self.artifact, self.day, self.grid)
