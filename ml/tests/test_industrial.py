from datetime import date, datetime, timezone
import unittest

import pandas as pd

from wildfire_risk.industrial import industrial_detection_ids
from wildfire_risk.labels import build_label_panel


class IndustrialLabelsTest(unittest.TestCase):
    def test_only_corroborated_detections_available_at_cutoff_are_excluded(self):
        day = date(2025, 1, 1)
        cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc)
        detections = pd.DataFrame(
            [
                ("industrial-a", "mixed", day, "h"),
                ("vegetation", "mixed", day, "h"),
                ("industrial-b", "industrial-only", day, "n"),
                ("future-review", "future", day, "n"),
                ("uncertain", "uncertain", day, "n"),
            ],
            columns=["detection_id", "h3_cell", "target_date", "confidence"],
        )
        review = pd.DataFrame(
            [
                ("industrial-a", "industrial_supported", "site A", "2024-12-31T00:00Z"),
                ("industrial-b", "industrial_supported", "site B", "2024-12-31T00:00Z"),
                ("future-review", "industrial_supported", "site C", "2025-01-02T00:00Z"),
                ("uncertain", "uncertain", "site D", "2024-12-31T00:00Z"),
            ],
            columns=["detection_id", "status", "evidence_ref", "available_at"],
        )
        result = build_label_panel(
            detections,
            h3_cells=["mixed", "industrial-only", "future", "uncertain"],
            start_date=day,
            end_date=day,
            accepted_confidence=frozenset({"nominal", "high"}),
            industrial_review=review,
            policy_cutoff=cutoff,
        ).set_index("h3_cell")
        self.assertEqual(result["detection_count"].to_dict(), {
            "future": 1, "industrial-only": 0, "mixed": 1, "uncertain": 1,
        })
        self.assertEqual(len(detections), 5)

    def test_review_rejects_naive_evidence_time(self):
        review = pd.DataFrame(
            [("id", "industrial_supported", "evidence", "2024-12-31")],
            columns=["detection_id", "status", "evidence_ref", "available_at"],
        )
        with self.assertRaisesRegex(ValueError, "availability must have a timezone"):
            industrial_detection_ids(
                review, as_of=datetime(2025, 1, 1, tzinfo=timezone.utc)
            )
