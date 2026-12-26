"""The Galicia weather view is dated, weather-only, cached and fails closed."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier
from time import sleep
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from google.api_core.exceptions import NotFound, PreconditionFailed, ServiceUnavailable

import galicia_weather
import main
from map_storage_budget import GALICIA_READ_DAILY_LIMIT
from published_map import CloudMapSnapshotStore, MapSnapshotStore


MAX_BYTES = 256_000
NOON = datetime(2026, 7, 15, 12, tzinfo=timezone.utc)
TODAY = date(2026, 7, 15)
TOMORROW = date(2026, 7, 16)
SECRET = "private-bucket-internal-detail"


def forecast(day: date, **overrides) -> bytes:
    document = {
        "type": "FeatureCollection",
        "mode": "prospective_experimental",
        "target_date": day.isoformat(),
        "forecast_scope": "weather_only",
        "features": [
            {"type": "Feature", "geometry": None,
             "properties": {"name": "A Coruña", "temperature_c": 21.5}},
            {"type": "Feature", "geometry": None,
             "properties": {"name": "Ourense", "temperature_c": 33.0}},
        ],
        **overrides,
    }
    # Indentation and raw UTF-8 reveal any re-serialization by the route.
    return json.dumps(document, ensure_ascii=False, indent=1).encode("utf-8")


class GaliciaWeatherTestCase(unittest.TestCase):
    """Serve the real route from a fake store under a controlled clock."""

    @staticmethod
    def clear_cache():
        galicia_weather._load_day.cache_clear()
        galicia_weather._last_good.clear()

    def setUp(self):
        self.clear_cache()
        self.addCleanup(self.clear_cache)
        self.instant = NOON
        self.uptime = 3600.0  # The start of a 30-minute cache window.
        self.store = Mock()
        self.store.read_galicia_weather.side_effect = forecast

        clock = Mock(wraps=datetime)
        clock.now.side_effect = lambda tz=None: self.instant.astimezone(tz)
        for replacement in (
            patch.object(galicia_weather, "datetime", clock),
            patch.object(galicia_weather, "monotonic", lambda: self.uptime),
            patch.object(galicia_weather, "get_map_store", side_effect=lambda *_: self.store),
            patch.object(galicia_weather, "MAP_SNAPSHOT_DIR", ""),
            patch.object(galicia_weather, "MAP_SNAPSHOT_BUCKET", "test-bucket"),
            patch.object(main, "MAP_SNAPSHOT_ONLY", True),
            patch.object(main, "MAP_SNAPSHOT_BUCKET", "test-bucket"),
        ):
            replacement.start()
            self.addCleanup(replacement.stop)
        self.client = TestClient(main.create_app())
        self.addCleanup(self.client.close)

    @property
    def reads(self):
        return [call.args[0] for call in self.store.read_galicia_weather.call_args_list]

    def get(self, day):
        return self.client.get("/galicia-weather", params={"day": str(day)})

    def assert_unavailable(self, response):
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["Retry-After"], "60")
        self.assertNotIn("Cache-Control", response.headers)
        # The exact body proves that no storage or validation detail leaks.
        self.assertEqual(response.json(), {"detail": "Weather forecast unavailable"})


class GaliciaWeatherDateTest(GaliciaWeatherTestCase):
    def test_today_and_tomorrow_are_served_unchanged_with_public_headers(self):
        for day in (TODAY, TOMORROW):
            with self.subTest(day=day):
                response = self.get(day)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content, forecast(day))
                self.assertEqual(response.headers["Content-Type"], "application/geo+json")
                self.assertEqual(
                    response.headers["Cache-Control"], "public, max-age=300, s-maxage=900",
                )
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.reads, [TODAY, TOMORROW])

    def test_other_dates_are_not_found_without_reading_storage(self):
        for day in (TODAY - timedelta(days=1), TODAY + timedelta(days=2),
                    date(2025, 7, 15), date.min, date.max):
            with self.subTest(day=day):
                self.assertEqual(self.get(day.isoformat()).status_code, 404)
        self.store.read_galicia_weather.assert_not_called()

    def test_invalid_or_absent_date_is_rejected_without_reading_storage(self):
        for value in ("2026-02-30", "tomorrow", "", "../latest-map"):
            with self.subTest(value=value):
                self.assertEqual(self.get(value).status_code, 422)
        self.assertEqual(self.client.get("/galicia-weather").status_code, 422)
        self.store.read_galicia_weather.assert_not_called()

    def test_madrid_date_applies_when_it_differs_from_utc(self):
        for instant, utc_day in (
            (datetime(2026, 7, 15, 22, 30, tzinfo=timezone.utc), date(2026, 7, 15)),
            (datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc), date(2026, 12, 31)),
        ):
            with self.subTest(instant=instant):
                self.instant = instant
                self.store.read_galicia_weather.reset_mock()
                madrid_day = utc_day + timedelta(days=1)
                self.assertEqual(self.get(utc_day).status_code, 404)
                self.assertEqual(self.get(madrid_day).status_code, 200)
                self.assertEqual(self.get(madrid_day + timedelta(days=1)).status_code, 200)
                self.assertEqual(self.reads, [madrid_day, madrid_day + timedelta(days=1)])

    def test_madrid_midnight_follows_the_seasonal_offset(self):
        # In winter 22:30 UTC is still the same day in Madrid (UTC+1).
        self.instant = datetime(2026, 12, 30, 22, 30, tzinfo=timezone.utc)
        self.assertEqual(self.get("2026-12-30").status_code, 200)
        self.assertEqual(self.get("2027-01-01").status_code, 404)


class GaliciaWeatherFailureTest(GaliciaWeatherTestCase):
    def test_reader_opens_the_configured_bucket_without_writer_access(self):
        self.assertEqual(self.get(TODAY).status_code, 200)
        galicia_weather.get_map_store.assert_called_once_with("", "test-bucket")

    def test_missing_artifact_is_not_found_with_a_short_cache(self):
        self.store.read_galicia_weather.side_effect = FileNotFoundError(SECRET)
        response = self.get(TODAY)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=60, s-maxage=300")
        self.assertEqual(response.content, b"")

    def test_storage_failures_are_unavailable_without_internal_text(self):
        for error in (OSError(SECRET), PermissionError(SECRET), ValueError(SECRET)):
            with self.subTest(error=type(error).__name__):
                self.clear_cache()
                self.store.read_galicia_weather.reset_mock()
                self.store.read_galicia_weather.side_effect = error
                self.assert_unavailable(self.get(TODAY))
                self.assertEqual(self.reads, [TODAY])

    def test_store_configuration_failure_is_unavailable(self):
        galicia_weather.get_map_store.side_effect = OSError(SECRET)
        self.assert_unavailable(self.get(TODAY))

    def test_invalid_documents_are_unavailable(self):
        weather = {"type": "Feature", "properties": {"temperature_c": 20}}
        risk = {"type": "Feature", "properties": {"temperature_c": 20, "probability": 0.4}}
        documents = {
            "malformed JSON": b'{"type": "' + SECRET.encode(),
            "empty body": b"",
            "invalid UTF-8": b"\xff\xfe\xfa",
            "not an object": b"[]",
            "wrong type": forecast(TODAY, type="Feature"),
            "wrong mode": forecast(TODAY, mode=SECRET),
            "wrong target_date": forecast(TOMORROW),
            "wrong forecast_scope": forecast(TODAY, forecast_scope="fire_risk"),
            "empty features": forecast(TODAY, features=[]),
            "null features": forecast(TODAY, features=None),
            "probability in the first feature": forecast(TODAY, features=[risk, weather]),
            "probability in the last feature": forecast(TODAY, features=[weather, risk]),
            "null probability": forecast(
                TODAY, features=[{"type": "Feature", "properties": {"probability": None}}]),
            "feature without properties": forecast(TODAY, features=[{"type": "Feature"}]),
            "null properties": forecast(TODAY, features=[{"properties": None}]),
        }
        for reason, content in documents.items():
            with self.subTest(reason=reason):
                # A cached failure would hide whether this document is rejected.
                self.clear_cache()
                self.store.read_galicia_weather.reset_mock()
                self.store.read_galicia_weather.side_effect = None
                self.store.read_galicia_weather.return_value = content
                self.assert_unavailable(self.get(TODAY))
                self.assertEqual(self.reads, [TODAY])


class GaliciaWeatherCacheTest(GaliciaWeatherTestCase):
    def test_storage_is_read_once_per_day_and_cache_window(self):
        for uptime in (3600.0, 4500.0, 5399.9):
            self.uptime = uptime
            self.assertEqual(self.get(TODAY).status_code, 200)
        self.assertEqual(self.reads, [TODAY])

        self.assertEqual(self.get(TOMORROW).status_code, 200)
        self.assertEqual(self.get(TODAY).content, forecast(TODAY))
        self.assertEqual(self.reads, [TODAY, TOMORROW])

    def test_new_cache_window_reads_new_content(self):
        self.assertEqual(self.get(TODAY).content, forecast(TODAY))
        updated = forecast(TODAY, revision=2)
        self.store.read_galicia_weather.side_effect = lambda _day: updated
        self.assertEqual(self.get(TODAY).content, forecast(TODAY))
        self.uptime = 5400.0
        self.assertEqual(self.get(TODAY).content, updated)
        self.assertEqual(self.reads, [TODAY, TODAY])

    def test_failures_are_read_once_per_window_and_the_next_window_recovers(self):
        for reason, failure in (
            ("storage error", OSError(SECRET)),
            ("invalid artifact", forecast(TODAY, mode=SECRET)),
            ("malformed JSON", b"{"),
            ("excessive nesting", b"[" * 200_000),
        ):
            with self.subTest(reason=reason):
                self.clear_cache()
                self.store.read_galicia_weather.reset_mock()
                self.store.read_galicia_weather.side_effect = [failure, forecast(TODAY)]
                for uptime in (3600.0, 4500.0, 5399.9):
                    self.uptime = uptime
                    self.assert_unavailable(self.get(TODAY))
                self.assertEqual(self.reads, [TODAY])

                self.uptime = 5400.0
                self.assertEqual(self.get(TODAY).content, forecast(TODAY))
                self.assertEqual(self.reads, [TODAY, TODAY])

    def test_failed_refresh_keeps_the_last_forecast_for_that_date(self):
        self.assertEqual(self.get(TODAY).status_code, 200)
        self.store.read_galicia_weather.side_effect = OSError(SECRET)
        self.uptime = 5400.0
        for _ in range(2):
            self.assertEqual(self.get(TODAY).content, forecast(TODAY))
        self.assertEqual(self.reads, [TODAY, TODAY])
        # A date that was never loaded has nothing to keep.
        self.assert_unavailable(self.get(TOMORROW))

    def test_kept_forecasts_do_not_accumulate(self):
        for offset in range(4):
            self.instant = NOON + timedelta(days=offset)
            for day in (TODAY, TOMORROW):
                self.assertEqual(self.get(day + timedelta(days=offset)).status_code, 200)
        self.assertEqual(len(galicia_weather._last_good), 2)

    def test_a_full_day_on_two_instances_fits_the_daily_allowance(self):
        # Start inside a window, so the day also touches a partial one.
        start = datetime(2026, 7, 15, 0, 0, tzinfo=timezone.utc)
        for minute in range(0, 24 * 60, 5):
            self.instant = start + timedelta(minutes=minute)
            self.uptime = 4000.0 + minute * 60
            today = self.instant.astimezone(galicia_weather.LOCAL).date()
            for day in (today, today + timedelta(days=1)):
                self.assertEqual(self.get(day).status_code, 200)
        self.assertLessEqual(2 * len(self.reads), GALICIA_READ_DAILY_LIMIT)

    def test_failure_for_one_day_does_not_affect_the_other(self):
        self.store.read_galicia_weather.side_effect = [OSError(SECRET), forecast(TOMORROW)]
        self.assert_unavailable(self.get(TODAY))
        self.assertEqual(self.get(TOMORROW).status_code, 200)
        self.assert_unavailable(self.get(TODAY))
        self.assertEqual(self.reads, [TODAY, TOMORROW])

    def test_missing_artifact_is_read_once_per_window(self):
        self.store.read_galicia_weather.side_effect = [
            FileNotFoundError(SECRET), forecast(TODAY),
        ]
        for _ in range(2):
            self.assertEqual(self.get(TODAY).status_code, 404)
        self.assertEqual(self.reads, [TODAY])
        self.uptime = 5400.0
        self.assertEqual(self.get(TODAY).status_code, 200)

    def test_concurrent_cold_requests_share_one_storage_read(self):
        barrier = Barrier(4)

        def slow_read(day):
            sleep(0.05)
            return forecast(day)

        def request(_index):
            barrier.wait(timeout=5)
            return galicia_weather.galicia_weather(TODAY)

        self.store.read_galicia_weather.side_effect = slow_read
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(request, range(4)))
        self.assertEqual([response.status_code for response in responses], [200] * 4)
        self.assertEqual(self.reads, [TODAY])


class LocalGaliciaWeatherStoreTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "galicia-weather" / "2026-07-15.geojson"
        self.store = MapSnapshotStore(directory.name)

    def test_round_trip_keeps_each_day_separate(self):
        for day in (TODAY, TOMORROW):
            self.store.publish_galicia_weather(day, forecast(day))
        for day in (TODAY, TOMORROW):
            self.assertEqual(self.store.read_galicia_weather(day), forecast(day))
        self.assertEqual(self.path.read_bytes(), forecast(TODAY))

    def test_absent_day_is_reported_as_missing(self):
        with self.assertRaises(FileNotFoundError):
            self.store.read_galicia_weather(TODAY)

    def test_size_limit_applies_to_writes_and_reads(self):
        largest = b"x" * MAX_BYTES
        self.store.publish_galicia_weather(TODAY, largest)
        self.assertEqual(self.store.read_galicia_weather(TODAY), largest)

        with self.assertRaises(ValueError):
            self.store.publish_galicia_weather(TODAY, largest + b"x")
        self.assertEqual(self.path.read_bytes(), largest)

        self.path.write_bytes(largest + b"x")
        with self.assertRaises(ValueError):
            self.store.read_galicia_weather(TODAY)


class CloudGaliciaWeatherStoreTest(GaliciaWeatherTestCase):
    OBJECT_NAME = "map-snapshots/versions/galicia-weather/2026-07-15.geojson"

    def setUp(self):
        super().setUp()
        self.bucket = Mock()
        self.blob = self.bucket.blob.return_value
        self.budget = Mock()
        self.store = CloudMapSnapshotStore(self.bucket, budget=self.budget)

    def test_write_is_create_only_and_reserves_once(self):
        writer = CloudMapSnapshotStore(self.bucket, budget=self.budget, writer=True)
        writer.publish_galicia_weather(TODAY, forecast(TODAY))
        self.budget.reserve.assert_called_once_with("write", writer=True, amount=1)
        self.bucket.blob.assert_called_once_with(self.OBJECT_NAME)
        self.blob.upload_from_string.assert_called_once()
        upload = self.blob.upload_from_string.call_args
        self.assertEqual(upload.args, (forecast(TODAY),))
        self.assertEqual(upload.kwargs["if_generation_match"], 0)
        self.assertIsNone(upload.kwargs["retry"])
        self.assertEqual(self.blob.cache_control, "private, no-store")

    def test_existing_object_is_not_replaced(self):
        self.blob.upload_from_string.side_effect = PreconditionFailed("exists")
        with self.assertRaises(PreconditionFailed):
            self.store.publish_galicia_weather(TODAY, forecast(TODAY))
        self.blob.upload_from_string.assert_called_once()
        self.budget.reserve.assert_called_once()

    def test_read_is_bounded_and_reserves_once(self):
        self.blob.download_as_bytes.return_value = forecast(TODAY)
        self.assertEqual(self.store.read_galicia_weather(TODAY), forecast(TODAY))
        self.budget.reserve.assert_called_once_with("galicia-read", writer=False, amount=1)
        self.bucket.blob.assert_called_once_with(self.OBJECT_NAME)
        self.blob.download_as_bytes.assert_called_once()
        download = self.blob.download_as_bytes.call_args.kwargs
        # The range end is inclusive, so one extra byte exposes an overflow.
        self.assertEqual((download["start"], download["end"]), (0, MAX_BYTES))
        self.assertIsNone(download["retry"])
        # The read holds the route lock, so a stalled download must end.
        self.assertEqual(download["timeout"], (3, 5))

    def test_size_limit_applies_to_writes_and_reads(self):
        largest = b"x" * MAX_BYTES
        self.blob.download_as_bytes.return_value = largest
        self.assertEqual(self.store.read_galicia_weather(TODAY), largest)
        self.blob.download_as_bytes.return_value = largest + b"x"
        with self.assertRaises(ValueError):
            self.store.read_galicia_weather(TODAY)

        self.store.publish_galicia_weather(TODAY, largest)
        self.budget.reset_mock()
        self.blob.upload_from_string.reset_mock()
        with self.assertRaises(ValueError):
            self.store.publish_galicia_weather(TODAY, largest + b"x")
        self.budget.reserve.assert_not_called()
        self.blob.upload_from_string.assert_not_called()

    def test_refused_reservation_blocks_storage(self):
        self.budget.reserve.side_effect = OSError(SECRET)
        with self.assertRaises(OSError):
            self.store.publish_galicia_weather(TODAY, forecast(TODAY))
        self.assert_unavailable(self.get(TODAY))
        self.bucket.blob.assert_not_called()

    def test_route_maps_cloud_results_and_reserves_once_per_window(self):
        self.blob.download_as_bytes.side_effect = NotFound(SECRET)
        self.assertEqual(self.get(TODAY).status_code, 404)

        self.uptime += galicia_weather.CACHE_SECONDS
        self.blob.download_as_bytes.side_effect = ServiceUnavailable(SECRET)
        self.budget.reset_mock()
        for _ in range(2):
            self.assert_unavailable(self.get(TODAY))
        self.budget.reserve.assert_called_once_with("galicia-read", writer=False, amount=1)

        self.uptime += galicia_weather.CACHE_SECONDS
        self.budget.reset_mock()
        self.blob.download_as_bytes.side_effect = None
        self.blob.download_as_bytes.return_value = forecast(TODAY)
        for _ in range(2):
            self.assertEqual(self.get(TODAY).content, forecast(TODAY))
        self.budget.reserve.assert_called_once_with("galicia-read", writer=False, amount=1)


class GaliciaWeatherRegistrationTest(unittest.TestCase):
    def test_route_requires_snapshot_only_mode_and_a_bucket(self):
        for snapshot_only, bucket, expected in (
            (True, "test-bucket", True),
            (True, "", False),
            (False, "test-bucket", False),
            (False, "", False),
        ):
            with (
                self.subTest(snapshot_only=snapshot_only, bucket=bucket),
                patch.object(main, "MAP_SNAPSHOT_ONLY", snapshot_only),
                patch.object(main, "MAP_SNAPSHOT_BUCKET", bucket),
            ):
                paths = {route.path for route in main.create_app().routes}
                self.assertEqual("/galicia-weather" in paths, expected)

    def test_route_is_absent_from_the_openapi_schema(self):
        with (
            patch.object(main, "MAP_SNAPSHOT_ONLY", True),
            patch.object(main, "MAP_SNAPSHOT_BUCKET", "test-bucket"),
        ):
            app = main.create_app()
        self.assertIn("/galicia-weather", {route.path for route in app.routes})
        # The endpoint is disabled here, but the schema can still be generated.
        paths = app.openapi()["paths"]
        self.assertIn("/fires", paths)
        self.assertNotIn("/galicia-weather", paths)


if __name__ == "__main__":
    unittest.main()
