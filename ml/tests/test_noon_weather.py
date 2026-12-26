from datetime import date, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from wildfire_risk import noon_weather
from wildfire_risk.noon_weather import collect, forecast_url


TODAY = date(2026, 7, 15)


def cell(index=0):
    return SimpleNamespace(h3_cell=f"cell-{index}", weather_latitude=42 + index / 100,
                           weather_longitude=-8.0)


def point(target, start, end):
    """Hourly values that reveal a wrong hour: temperature is the hour of the day."""
    count = ((end - start).days + 1) * 24
    first = datetime.combine(start, datetime.min.time())
    stamps = [first + timedelta(hours=hour) for hour in range(count)]
    return {
        "latitude": target.weather_latitude + 0.05, "longitude": target.weather_longitude,
        "utc_offset_seconds": 0,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "relative_humidity_2m": "%",
                         "wind_speed_10m": "km/h", "precipitation": "mm"},
        "hourly": {
            "time": [stamp.strftime("%Y-%m-%dT%H:%M") for stamp in stamps],
            "temperature_2m": [stamp.hour for stamp in stamps],
            "relative_humidity_2m": [40 + stamp.hour for stamp in stamps],
            "wind_speed_10m": [stamp.hour / 2 for stamp in stamps],
            "precipitation": [0.0] * count,
        },
    }


class NoonWeatherTest(unittest.TestCase):
    def setUp(self):
        self.cells = [cell(index) for index in range(3)]
        self.change = lambda points: None
        self.urls = []

    def load(self, url):
        self.urls.append(url)
        query = {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
        latitudes = query["latitude"].split(",")
        points = [
            point(next(c for c in self.cells if f"{c.weather_latitude:.6f}" == latitude),
                  date.fromisoformat(query["start_date"]), date.fromisoformat(query["end_date"]))
            for latitude in latitudes
        ]
        self.change(points)
        return (points if len(points) > 1 else points[0]), 2.5

    def collect(self, **options):
        return collect(self.cells, TODAY, load=self.load, **{"history_days": 2, **options})

    def test_returns_noon_values_for_history_today_and_tomorrow(self):
        rows, cost = self.collect()
        self.assertEqual(cost, 2.5)
        self.assertEqual([(row.h3_cell, row.day) for row in rows], [
            (target.h3_cell, TODAY + timedelta(days=offset))
            for target in self.cells for offset in (-2, -1, 0, 1)
        ])
        for row in rows:
            self.assertEqual((row.temperature_c, row.humidity_pct, row.wind_kmh), (12, 52, 6))

    def test_rain_covers_the_24_hours_that_end_at_noon(self):
        def rain(points):
            hourly = points[0]["hourly"]
            for stamp, amount in (
                ("2026-07-14T12:00", 100),  # Ends at yesterday's noon: belongs to yesterday.
                ("2026-07-14T13:00", 1.5), ("2026-07-15T12:00", 2.25),
                ("2026-07-15T13:00", 40),  # Falls after today's noon: belongs to tomorrow.
            ):
                hourly["precipitation"][hourly["time"].index(stamp)] = amount

        self.change = rain
        rows, _ = self.collect()
        self.assertEqual([row.rain_24h_mm for row in rows[:4]], [0, 100, 3.75, 40])

    def test_request_asks_for_the_units_and_days_that_the_index_needs(self):
        query = parse_qs(urlsplit(forecast_url(self.cells, TODAY, TODAY)).query)
        self.assertEqual(query["wind_speed_unit"], ["kmh"])
        self.assertEqual(query["timezone"], ["GMT"])
        self.assertEqual((query["start_date"], query["end_date"]), (["2026-07-14"], ["2026-07-15"]))

    def test_cells_are_requested_in_batches_and_keep_their_order(self):
        with patch.object(noon_weather, "BATCH_SIZE", 2):
            rows, cost = self.collect(history_days=0)
        self.assertEqual((len(self.urls), cost), (2, 5))
        self.assertEqual([row.h3_cell for row in rows[::2]], ["cell-0", "cell-1", "cell-2"])

    def test_incomplete_or_unexpected_data_is_rejected(self):
        noon = 24 * 3 + 12  # Today at 12:00 UTC.
        changes = {
            "missing point": lambda p: p.pop(),
            "local timestamps": lambda p: p[1].update(utc_offset_seconds=3600),
            "another place": lambda p: p[1].update(latitude=40.0),
            "points in another order": lambda p: p[0].update(longitude=-7.0),
            "wind in m/s": lambda p: p[1]["hourly_units"].update(wind_speed_10m="m/s"),
            "missing noon value": lambda p: p[1]["hourly"]["temperature_2m"].__setitem__(noon, None),
            "not a number": lambda p: p[1]["hourly"]["wind_speed_10m"].__setitem__(noon, float("nan")),
            "impossible humidity": lambda p: p[1]["hourly"]["relative_humidity_2m"].__setitem__(noon, 101),
            "missing rain hour": lambda p: p[1]["hourly"]["precipitation"].__setitem__(noon - 5, None),
            "short series": lambda p: p[1]["hourly"]["precipitation"].pop(),
            "duplicate hour": lambda p: p[1]["hourly"]["time"].__setitem__(1, p[1]["hourly"]["time"][0]),
            "missing last day": lambda p: [series.__delitem__(slice(-24, None))
                                           for series in p[1]["hourly"].values()],
            "no hourly data": lambda p: p[1].pop("hourly"),
        }
        for reason, change in changes.items():
            with self.subTest(reason=reason):
                self.change = change
                with self.assertRaises(ValueError):
                    self.collect()

    def test_unknown_quota_cost_is_not_reported_as_a_number(self):
        rows, cost = collect(self.cells, TODAY, history_days=0,
                             load=lambda url: (self.load(url)[0], None))
        self.assertEqual((len(rows), cost), (6, None))


if __name__ == "__main__":
    unittest.main()
