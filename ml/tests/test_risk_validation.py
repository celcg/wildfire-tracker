from datetime import date, timedelta
import unittest

import pandas as pd

from wildfire_risk.risk_validation import evaluate, flag_top, high_level_lift


def frame(rows):
    return pd.DataFrame(rows, columns=["h3_cell", "target_date", "fwi", "fwi_level", "risk_level",
                                       "label_detection"])


def season(detection, risk=lambda cell, level: level):
    """Ten cells during 20 weeks a year. Cell 0 has the highest FWI."""
    rows = []
    for year in (2024, 2025):
        for offset in range(140):
            for cell in range(10):
                level = 3 if cell < 2 else 1
                rows.append((f"c{cell}", date(year, 6, 1) + timedelta(days=offset), 30.0 - cell,
                             level, risk(cell, level), int(detection(cell, offset))))
    return frame(rows)


class RiskValidationTest(unittest.TestCase):
    def test_lift_compares_detections_with_time_at_high_levels(self):
        day = date(2025, 8, 1)
        rows = [(f"c{i}", day, 1.0, 3 if i < 2 else 0, 0, int(i in (0, 5))) for i in range(10)]
        result = high_level_lift(frame(rows), "fwi_level")
        self.assertEqual((result["time_share_high"], result["detection_share_high"], result["lift"]),
                         (0.2, 0.5, 2.5))

    def test_both_levels_flag_the_same_area(self):
        data = season(lambda cell, offset: False, lambda cell, level: 5 if cell > 6 else level)
        for daily in (False, True):
            counts = {int(flag_top(data, level, daily=daily).sum()) for level in ("fwi_level", "risk_level")}
            self.assertEqual(counts, {280})

    def test_index_that_finds_detections_passes_and_useless_vegetation_does_not(self):
        report = evaluate(season(lambda cell, offset: cell == 0 and offset % 5 == 0))
        self.assertTrue(report["fwi_passes"])
        self.assertFalse(report["vegetation_passes"])

    def test_vegetation_passes_only_when_it_captures_more(self):
        useful = season(lambda cell, offset: cell == 9 and offset % 5 == 0,
                        lambda cell, level: 4 if cell == 9 else level)
        self.assertTrue(evaluate(useful)["vegetation_passes"])
        harmful = season(lambda cell, offset: cell == 0 and offset % 5 == 0,
                         lambda cell, level: 4 if cell == 9 else level)
        self.assertFalse(evaluate(harmful)["vegetation_passes"])

    def test_detections_away_from_high_levels_fail_the_index(self):
        self.assertFalse(evaluate(season(lambda cell, offset: cell == 9 and offset % 5 == 0))["fwi_passes"])


if __name__ == "__main__":
    unittest.main()
