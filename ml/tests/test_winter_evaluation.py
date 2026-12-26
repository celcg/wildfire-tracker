from datetime import date
import unittest
import pandas as pd
from wildfire_risk.historical_demo import FORECAST_FEATURES, SEASON_FEATURES
from wildfire_risk.winter_evaluation import evaluate_winter

class WinterTest(unittest.TestCase):
    def test_winter_and_future_rows_never_enter_training(self):
        rows = []
        for day in (date(2024, 7, 1), date(2024, 9, 1), date(2024, 12, 1), date(2025, 3, 1)):
            for i in range(2):
                rows.append(dict(h3_cell=str(i), target_date=day, label_detection=i,
                                 **{feature: float(i) for feature in FORECAST_FEATURES + SEASON_FEATURES}))
        result = evaluate_winter(pd.DataFrame(rows))
        self.assertEqual(result['coverage']['train']['last_date'], '2024-07-01')
        self.assertEqual(result['coverage']['winter_test']['last_date'], '2024-12-01')
        self.assertEqual(result['coverage']['winter_test']['rows'], 2)
        self.assertEqual(set(result['models']), {'seasonal', 'forecast_only', 'forecast_and_calendar'})
