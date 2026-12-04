from datetime import date
import unittest

import pandas as pd
from shapely.geometry import box

from wildfire_risk.galicia_activity import build_activity


class GaliciaActivityTest(unittest.TestCase):
    def test_calendar_days_provinces_and_observed_spans(self):
        frame = pd.DataFrame([
            ("2024-06-02T22:15:00Z", 42, -8, "nominal"),
            ("2024-06-03T02:15:00Z", 42, -8, "high"),
            ("2024-06-03T12:15:00Z", 42, -7, "nominal"),
            ("2024-06-03T13:15:00Z", 42, -7, "low"),
        ], columns=["observed_at_utc", "latitude", "longitude", "confidence"])
        frame["frp_mw"] = 1.0
        frame["satellite"] = "S-NPP"
        report = build_activity(frame, {"Ourense": box(-8.5, 41.5, -7.5, 42.5)},
                                date(2024, 6, 2), date(2024, 7, 1))
        total, june, july = report["periods"]
        self.assertEqual(total["detections"], 3)
        self.assertEqual(total["clusters"], 2)
        self.assertEqual(total["mean_span_hours"], 4)
        self.assertEqual(total["clusters_with_span"], 1)
        self.assertEqual([row["detections"] for row in total["daily"][:2]], [0, 3])
        self.assertEqual(june["detections_per_day"], 0.1)
        self.assertEqual(july["detections"], 0)
        self.assertIsNone(july["mean_span_hours"])
        self.assertEqual({row["name"]: row["detections"] for row in total["provinces"]},
                         {"A Coruña": 0, "Lugo": 0, "Ourense": 2, "Pontevedra": 0, "Sin asignar": 1})
        self.assertEqual(report["days"]["2024-06-03"]["detections"], 3)
        self.assertEqual(report["days"]["2024-06-03"]["mean_span_hours"], 4)
        self.assertIsNone(report["days"]["2024-07-01"]["mean_span_hours"])
