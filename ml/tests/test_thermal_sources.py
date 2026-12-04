from datetime import datetime
import unittest

import pandas as pd

from wildfire_risk.industrial import industrial_detection_ids
from wildfire_risk.thermal_sources import (
    REQUIRED_COLUMNS,
    find_thermal_candidates,
    recurrence_exclusion_catalogue,
)


def detection(identifier, observed, longitude=-8.0, available=None):
    return (identifier, 43.0, longitude, observed, available or observed)


class ThermalCandidatesTest(unittest.TestCase):
    def find(self, rows, cutoff="2025-05-01T00:00:00+00:00"):
        return find_thermal_candidates(
            pd.DataFrame(rows, columns=REQUIRED_COLUMNS),
            as_of=datetime.fromisoformat(cutoff),
        )

    def test_counts_local_days_and_requires_evidence_available_at_cutoff(self):
        days = [f"2025-01-{day:02}T12:00:00Z" for day in range(1, 15)]
        rows = [detection(str(i), observed) for i, observed in enumerate(days)]
        rows += [
            detection("same-local-day", "2025-01-13T23:30:00Z"),
            detection("day15", "2025-01-14T23:30:00Z",
                      available="2025-02-02T00:00:00Z"),
        ]
        self.assertTrue(self.find(rows, "2025-02-01T00:00:00+00:00").empty)
        self.assertTrue(self.find([]).empty)
        candidates = self.find(rows)
        self.assertEqual(candidates["max_days_in_30"].tolist(), [15, 15])
        self.assertEqual(candidates["center_detection_id"].tolist(), ["0", "0"])
        review = recurrence_exclusion_catalogue(candidates)
        cutoff = datetime.fromisoformat("2025-05-01T00:00:00+00:00")
        self.assertEqual(industrial_detection_ids(review, as_of=cutoff),
                         frozenset(row[0] for row in rows))

    def test_compares_radii_without_chaining_and_counts_consecutive_months(self):
        rows = [
            detection("anchor", "2025-01-11T12:00:00Z"),
            detection("b", "2025-02-11T12:00:00Z", -7.996),
            detection("c", "2025-03-11T12:00:00Z", -7.992),
            detection("d", "2025-04-11T12:00:00Z", -7.992),
        ]
        candidates = self.find(rows[::-1])
        candidate = candidates.iloc[0]
        self.assertEqual(candidate["radius_m"], 1000)
        self.assertEqual(candidate["max_consecutive_months"], 4)
        self.assertEqual(candidate["detection_ids"], ["anchor", "b", "c", "d"])
        self.assertTrue(recurrence_exclusion_catalogue(candidates).empty)
        self.assertTrue(self.find([rows[i] for i in (0, 1, 3)]).empty)

    def test_excludes_day_at_the_far_edge_of_the_rolling_window(self):
        days = [f"2025-01-{day:02}T12:00:00Z" for day in range(1, 15)]
        rows = [detection(str(i), observed) for i, observed in enumerate(days)]
        self.assertTrue(self.find(rows + [detection("edge", "2025-01-31T12:00:00Z")]).empty)
        self.assertEqual(
            self.find(rows + [detection("edge", "2025-01-30T12:00:00Z")])[
                "max_days_in_30"
            ].tolist(),
            [15, 15],
        )

    def test_requires_a_timezone(self):
        rows = [detection("a", "2025-01-01")]
        with self.assertRaisesRegex(ValueError, "must include a timezone"):
            self.find(rows)
