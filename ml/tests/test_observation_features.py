from datetime import date, datetime, timezone
import unittest
from wildfire_risk.observation_features import extract

class ObservationFeatureTest(unittest.TestCase):
    def payload(self):
        return {'listHorarios': [{'idEstacion': 1, 'listaInstantes': [
            {'instanteLecturaUTC': '2024-10-27T00:00:00', 'listaMedidas': [
                {'codigoParametro': 'PP_SUM_1.5m', 'lnCodigoValidacion': 1, 'valor': 2}]},
            {'instanteLecturaUTC': '2024-10-27T01:00:00', 'listaMedidas': [
                {'codigoParametro': 'PP_SUM_1.5m', 'lnCodigoValidacion': 0, 'valor': 99}]}]}]}

    def test_partial_original_only_and_dst(self):
        result = extract(self.payload(), target_day=date(2024, 10, 28),
                         acquired_at=datetime(2024, 10, 27, 22, tzinfo=timezone.utc))
        rain = result['stations'][0]['features']['precipitation']
        self.assertEqual(rain['expected_hours'], 25)
        self.assertEqual(rain['valid_original_hours'], 1)
        self.assertEqual(rain['observed_value'], 2)
        self.assertFalse(rain['complete_day'])

    def test_late_and_naive_capture_rejected(self):
        for stamp in (datetime(2024, 10, 28, tzinfo=timezone.utc), datetime(2024, 10, 27)):
            with self.assertRaises(ValueError):
                extract(self.payload(), target_day=date(2024, 10, 28), acquired_at=stamp)

    def test_conflicting_duplicates_are_unusable(self):
        payload = self.payload()
        duplicate = {'instanteLecturaUTC': '2024-10-27T00:00:00', 'listaMedidas': [
            {'codigoParametro': 'PP_SUM_1.5m', 'lnCodigoValidacion': 1, 'valor': 3}]}
        payload['listHorarios'][0]['listaInstantes'].append(duplicate)
        result = extract(payload, target_day=date(2024, 10, 28),
                         acquired_at=datetime(2024, 10, 27, 22, tzinfo=timezone.utc))
        self.assertIsNone(result['stations'][0]['features']['precipitation']['observed_value'])
