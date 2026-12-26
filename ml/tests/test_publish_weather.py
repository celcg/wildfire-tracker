from contextlib import redirect_stdout
from datetime import date, datetime, timezone
import importlib
import io
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from google.api_core.exceptions import PreconditionFailed
from shapely.geometry import box, mapping

import wildfire_risk.release_check

MADRID = ZoneInfo("Europe/Madrid")
MODULE = "wildfire_risk.publish_weather"


class PublishWeatherTest(unittest.TestCase):
    def setUp(self):
        # published_map lives in another branch, and the real config reads the environment.
        config = ModuleType("config")
        config.MAP_SNAPSHOT_BUCKET, config.MAP_SNAPSHOT_DIR = "test-bucket", ""
        published_map = ModuleType("published_map")
        published_map.get_map_store = Mock()
        modules = patch.dict(sys.modules, {"config": config, "published_map": published_map})
        modules.start()
        self.addCleanup(modules.stop)
        sys.modules.pop(MODULE, None)
        self.publisher = importlib.import_module(MODULE)
        self.addCleanup(wildfire_risk.__dict__.pop, "publish_weather", None)

        self.day = date(2026, 12, 8)
        self.store = published_map.get_map_store.return_value
        self.store.read_galicia_weather.side_effect = FileNotFoundError
        cell = box(-9, 42, -8, 43)
        self.artifact = {
            "type": "FeatureCollection", "mode": "prospective_experimental",
            "forecast_scope": "weather_only", "target_date": self.day.isoformat(),
            "forecast_run_utc": "2026-12-07T06:00:00+00:00",
            "metadata_available_at_utc": "2026-12-07T10:00:00+00:00",
            "generated_at": "2026-12-07T18:05:00+00:00",
            "features": [{
                "type": "Feature", "geometry": mapping(cell),
                "properties": {"h3_cell": "cell", "temperature_max": 15,
                               "humidity_min": 60, "wind_max": 7, "rain_sum": 0},
            }],
        }
        clock = Mock(wraps=datetime)
        clock.now.return_value = datetime(2026, 12, 7, 19, 5, tzinfo=MADRID)
        self.run_mock = Mock(side_effect=self.generate)
        for name, replacement in {
            "datetime": clock, "run": self.run_mock, "load_boundary_source": Mock(),
            "validate_boundary_file": Mock(), "load_geojson_boundary": Mock(),
            "build_h3_grid": Mock(return_value=[
                SimpleNamespace(h3_cell="cell", clipped_geometry=cell)]),
        }.items():
            replaced = patch.object(self.publisher, name, replacement)
            replaced.start()
            self.addCleanup(replaced.stop)

    def generate(self, command, **options):
        # Unusual spacing proves that the file is published without reserializing it.
        self.content = json.dumps(self.artifact, indent=3).encode() + b"\n\n"
        output, day = Path(command[5]), command[command.index("--day") + 1]
        (output / f"{day}.geojson").write_bytes(self.content)

    def publish(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.publisher.main()
        return output.getvalue()

    def test_schedules_tomorrow_from_seven_in_the_evening_in_madrid(self):
        for now, expected in (
            (datetime(2026, 12, 7, 18, 59, 59, tzinfo=MADRID), date(2026, 12, 7)),
            (datetime(2026, 12, 7, 19, tzinfo=MADRID), date(2026, 12, 8)),
            # Madrid is already on the next day.
            (datetime(2026, 12, 7, 23, 30, tzinfo=timezone.utc), date(2026, 12, 8)),
            (datetime(2026, 7, 31, 22, 30, tzinfo=timezone.utc), date(2026, 8, 1)),
            # Summer time ends on 25 October 2026, so 19:00 moves from 17:00 to 18:00 UTC.
            (datetime(2026, 10, 24, 17, tzinfo=timezone.utc), date(2026, 10, 25)),
            (datetime(2026, 10, 25, 17, tzinfo=timezone.utc), date(2026, 10, 25)),
            (datetime(2026, 10, 25, 18, tzinfo=timezone.utc), date(2026, 10, 26)),
        ):
            with self.subTest(now=now):
                self.assertEqual(self.publisher.scheduled_day(now), expected)

    def test_keeps_an_existing_artifact(self):
        self.store.read_galicia_weather.side_effect = None
        self.assertIn("already published for 2026-12-08", self.publish())
        self.store.read_galicia_weather.assert_called_once_with(self.day)
        self.run_mock.assert_not_called()
        self.store.publish_galicia_weather.assert_not_called()

    def test_publishes_the_exact_bytes_for_the_scheduled_day(self):
        self.assertIn("Published Galicia weather for 2026-12-08 (1 cells)", self.publish())
        self.publisher.get_map_store.assert_called_once_with("", "test-bucket", writer=True)
        self.store.publish_galicia_weather.assert_called_once_with(self.day, self.content)
        self.assertIn("--weather-only", self.run_mock.call_args.args[0])
        self.assertTrue(self.run_mock.call_args.kwargs["check"])

    def test_never_publishes_an_invalid_artifact(self):
        self.artifact["features"][0]["properties"]["probability"] = 0.1
        with self.assertRaisesRegex(ValueError, "cannot contain probabilities"):
            self.publish()
        self.run_mock.assert_called_once()
        self.store.publish_galicia_weather.assert_not_called()

    def test_reports_a_concurrent_publication_without_failing(self):
        self.store.publish_galicia_weather.side_effect = PreconditionFailed("exists")
        self.assertIn("Another execution already published", self.publish())
        self.store.publish_galicia_weather.assert_called_once()

    def test_exits_without_a_bucket(self):
        with patch.object(self.publisher, "MAP_SNAPSHOT_BUCKET", ""):
            with self.assertRaisesRegex(SystemExit, "snapshot bucket"):
                self.publish()
        self.publisher.get_map_store.assert_not_called()
        self.run_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
