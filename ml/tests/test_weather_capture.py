from datetime import date, datetime, timezone
import unittest

from wildfire_risk.weather_capture import summarize_observations


class WeatherCaptureTest(unittest.TestCase):
    def test_distinguishes_original_interpolated_and_missing_measurements(self):
        day = date(2026, 11, 28)
        payload = {"listHorarios": [{"idEstacion": 10045, "listaInstantes": [
            {"instanteLecturaUTC": f"2026-11-27T{hour:02d}:00:00",
             "listaMedidas": [{"codigoParametro": "TA_MAX_1.5m",
                               "lnCodigoValidacion": flag, "valor": value}]}
            for hour, flag, value in ((10, 1, 12.5), (11, 5, 13), (12, 0, 14),
                                      (13, 9, -9999), (14, 1, None))
        ]}]}
        result = summarize_observations(
            payload, target_day=day,
            acquired_at=datetime(2026, 11, 27, 22, tzinfo=timezone.utc),
        )
        self.assertEqual(result["stations"]["10045"]["parameter_hours"]["temperature_max"],
                         {"valid_original": 1, "valid_interpolated": 1, "provisional": 1,
                          "unusable": 2, "missing": 19})

    def test_counts_both_repeated_local_hours_and_rejects_future_readings(self):
        target = date(2024, 10, 28)
        payload = {"listHorarios": [{"idEstacion": 10045, "listaInstantes": [
            {"instanteLecturaUTC": stamp}
            for stamp in ("2024-10-26T21:00:00", "2024-10-27T00:00:00",
                          "2024-10-27T01:00:00", "2024-10-27T01:00:00",
                          "2024-10-27T22:00:00", "2024-10-27T23:00:00")
        ]}]}
        result = summarize_observations(
            payload, target_day=target,
            acquired_at=datetime(2024, 10, 27, 21, tzinfo=timezone.utc),
        )
        self.assertEqual(result["expected_yesterday_hours"], 25)
        self.assertTrue(result["captured_by_cutoff"])
        self.assertEqual(result["stations"]["10045"]["reading_timestamps"], 2)
        self.assertIsNone(result["stations"]["10124"])
        late = summarize_observations(
            payload, target_day=target,
            acquired_at=datetime(2024, 10, 28, tzinfo=timezone.utc),
        )
        self.assertFalse(late["captured_by_cutoff"])
        self.assertEqual(late["stations"]["10045"]["reading_timestamps"], 3)
