from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from risk_demo import register_risk_demo


class RiskDemoTest(unittest.TestCase):
    def test_is_hidden_by_default_and_in_cloud_run(self):
        for env in ({}, {"WILDFIRE_LOCAL_RISK_DEMO_DIR": ".", "K_SERVICE": "wildfire"}):
            with self.subTest(env=env), patch.dict("os.environ", env, clear=True):
                app = FastAPI()
                register_risk_demo(app)
                client = TestClient(app)
                self.assertEqual(client.get("/risk-demo/dates").status_code, 404)
                self.assertEqual(client.get("/risk-demo/activity").status_code, 404)

    def test_serves_only_index_and_iso_date_artifacts(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "index.json").write_text('{"dates":["2024-07-11"]}')
            (path / "2024-07-11.geojson").write_text('{"type":"FeatureCollection","features":[]}')
            (path / "2024-07-12.geojson").write_text('{"type":"FeatureCollection","features":[]}')
            with patch.dict("os.environ", {"WILDFIRE_LOCAL_RISK_DEMO_DIR": directory}, clear=True):
                app = FastAPI()
                register_risk_demo(app)
            client = TestClient(app)
            self.assertEqual(client.get("/risk-demo/dates").json()["dates"], ["2024-07-11"])
            self.assertEqual(client.get("/risk-demo?day=2024-07-11").headers["content-type"],
                             "application/geo+json")
            self.assertEqual(client.get("/risk-demo?day=2024-07-12").status_code, 404)
            self.assertEqual(client.get("/risk-demo?day=../index.json").status_code, 422)

    def test_historical_and_weather_artifacts_can_coexist_with_activity(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            history = "retrospective_exploratory"
            weather = "prospective_experimental"
            (path / "historical-index.json").write_text(
                '{"mode":"retrospective_exploratory","dates":["2024-09-01"]}'
            )
            (path / "prospective-index.json").write_text(
                '{"mode":"prospective_experimental","dates":["2026-12-03"]}'
            )
            (path / "activity.json").write_text('{"periods":[]}')
            (path / "2024-09-01.geojson").write_text('{"type":"FeatureCollection","features":[]}')
            with patch.dict("os.environ", {"WILDFIRE_LOCAL_RISK_DEMO_DIR": directory}, clear=True):
                app = FastAPI()
                register_risk_demo(app)
            client = TestClient(app)
            self.assertEqual(client.get("/risk-demo/dates").json()["mode"], history)
            self.assertEqual(client.get("/risk-demo/dates", params={"mode": weather}).json()["dates"],
                             ["2026-12-03"])
            self.assertEqual(client.get("/risk-demo/activity").json(), {"periods": []})
            for mode, status in ((history, 200), (weather, 404), ("../activity", 422)):
                with self.subTest(mode=mode):
                    self.assertEqual(client.get("/risk-demo", params={
                        "day": "2024-09-01", "mode": mode,
                    }).status_code, status)
