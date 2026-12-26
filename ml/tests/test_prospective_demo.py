from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from shapely.geometry import Point
from wildfire_risk import prospective_demo as demo

class ProspectiveTest(unittest.TestCase):
    def test_weather_only_never_loads_model_or_writes_probability_and_keeps_dates(self):
        reference = datetime(2024, 12, 1, 12, tzinfo=timezone.utc)
        selection = SimpleNamespace(reference_time=reference, available_at=reference, points=[{}])
        cell = SimpleNamespace(h3_cell='cell', clipped_geometry=Point(0, 0))
        point = SimpleNamespace(weather_latitude=42, weather_longitude=-8)
        def select(*args, **kwargs):
            kwargs['load_run'](reference)
            return selection
        with TemporaryDirectory() as directory, ExitStack() as stack:
            output = Path(directory)
            (output / 'prospective-index.json').write_text(json.dumps({'dates': ['2024-12-01']}))
            stack.enter_context(patch.object(demo, 'load_geojson_boundary', return_value=None))
            stack.enter_context(patch.object(demo, 'build_h3_grid', return_value=[cell]))
            stack.enter_context(patch.object(demo, 'pilot_points', return_value=([point], [0])))
            stack.enter_context(patch.object(demo, 'select_ifs_run', side_effect=select))
            stack.enter_context(patch.object(demo, 'summarize_point', return_value=dict.fromkeys(demo.FORECAST_FEATURES, 1)))
            stack.enter_context(patch.object(demo, 'fetch_json', return_value=({'reference_time': reference.isoformat()}, 'Sun, 01 Dec 2024 13:00:00 GMT')))
            load = stack.enter_context(patch.object(demo.joblib, 'load'))
            stack.enter_context(patch('sys.argv', ['demo', 'boundary', 'missing-model', directory, '--day', '2024-12-02', '--weather-only']))
            demo.main()
            load.assert_not_called()
            document = json.loads((output / '2024-12-02.geojson').read_text())
            self.assertEqual(document['forecast_scope'], 'weather_only')
            self.assertNotIn('probability', document['features'][0]['properties'])
            self.assertEqual(json.loads((output / 'prospective-index.json').read_text())['dates'], ['2024-12-01', '2024-12-02'])
