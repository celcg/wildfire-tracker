from datetime import date, datetime, timedelta, timezone
import unittest

from wildfire_risk.weather_capture import issuance_utc
from wildfire_risk.weather_forecasts import VARIABLES, select_ifs_run


DAY = date(2024, 10, 27)
UTC = timezone.utc


def run(hour):
    return datetime(2024, 10, 26, hour, tzinfo=UTC)


def forecast():
    start = issuance_utc(DAY)
    hourly = {
        "time": [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(26)],
        **{variable: [1.0] * 26 for variable in VARIABLES},
    }
    return {"utc_offset_seconds": 0, "hourly": hourly}


class IFSSelectionTest(unittest.TestCase):
    def test_skips_late_run_and_incomplete_rain_even_on_long_day(self):
        selected = []

        def load(reference):
            selected.append(reference.hour)
            point = forecast()
            if reference.hour == 6:
                point["hourly"]["precipitation"][-1] = None
            return point

        result = select_ifs_run(
            DAY, availability={run(12): issuance_utc(DAY) - timedelta(minutes=9),
                               run(6): run(12), run(0): run(6)},
            load_run=load, point_count=1,
        )
        self.assertEqual(selected, [6, 0])
        self.assertEqual(result.reference_time, run(0))
        self.assertEqual(result.rejected[12], "availability_outside_cutoff")
        self.assertIn("precipitation", result.rejected[6])

    def test_does_not_fetch_when_availability_is_unknown(self):
        def unexpected(_):
            self.fail("A run without proven availability must not be requested")

        result = select_ifs_run(DAY, availability={}, load_run=unexpected, point_count=1)
        self.assertIsNone(result.reference_time)
        self.assertEqual(result.rejected, dict.fromkeys((12, 6, 0), "availability_unknown"))
