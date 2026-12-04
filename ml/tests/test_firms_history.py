from datetime import date
import unittest

from wildfire_risk.firms_history import incomplete_local_days, standard_missing_dates


class FirmsHistoryTest(unittest.TestCase):
    def test_reads_only_standard_suomi_npp_missing_days(self):
        response = {"success": True, "rowCount": 2, "html": (
            "<tr><td>2024-06-01</td><td>Suomi NPP (VIIRS)</td>"
            "<td>2025-01-03</td><td>Suomi NPP (VIIRS)</td></tr>"
            "<tr><td>2024-06-02</td><td>NOAA-20 (VIIRS)</td><td></td><td></td></tr>"
        )}
        self.assertEqual(standard_missing_dates(response), {date(2024, 6, 1)})

    def test_requires_both_utc_dates_around_local_midnight(self):
        first = date(2024, 3, 31)
        second = date(2024, 4, 1)
        self.assertEqual(incomplete_local_days(first, second, {first, second}), {first})
        self.assertFalse(incomplete_local_days(first, second, {
            date(2024, 3, 30), first, second,
        }))

    def test_one_missing_utc_day_affects_two_local_dates(self):
        start = date(2024, 10, 26)
        end = date(2024, 10, 28)
        available = {date(2024, 10, 25), date(2024, 10, 26), date(2024, 10, 28)}
        self.assertEqual(incomplete_local_days(start, end, available), {
            date(2024, 10, 27), date(2024, 10, 28),
        })
