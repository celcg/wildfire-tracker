from pathlib import Path
import unittest

from wildfire_risk.risk_level import LEVEL_NAMES, load_vegetation, risk_level, vegetation_step


VEGETATION = Path(__file__).resolve().parents[1] / "config" / "galicia-vegetation.json"


class RiskLevelTest(unittest.TestCase):
    def test_table_uses_the_agreed_bounds(self):
        for cover, step in ((0, -1), (0.4999, -1), (0.50, 0), (0.80, 0), (0.8001, 1), (1, 1)):
            with self.subTest(cover=cover):
                self.assertEqual(vegetation_step(cover), step)

    def test_unmapped_land_matters_only_when_it_could_change_the_step(self):
        self.assertEqual(vegetation_step(0.60, 0.15), 0)
        self.assertEqual(vegetation_step(0.90, 0.10), 1)
        self.assertIsNone(vegetation_step(0.45, 0.07))
        self.assertIsNone(vegetation_step(0.70, 0.15))
        self.assertIsNone(vegetation_step(None, 1.0))

    def test_level_moves_one_step_and_stays_inside_the_scale(self):
        self.assertEqual([risk_level(25, step) for step in (-1, 0, 1, None)],
                         ["moderate", "high", "very_high", "high"])
        self.assertEqual(risk_level(0, -1), "very_low")
        self.assertEqual(risk_level(90, 1), "extreme")

    def test_invalid_input_is_rejected(self):
        for call in (lambda: vegetation_step(1.2), lambda: vegetation_step(-0.1),
                     lambda: vegetation_step(0.5, 2), lambda: risk_level(10, 2)):
            with self.assertRaises(ValueError):
                call()

    def test_versioned_file_covers_every_galicia_cell(self):
        steps = load_vegetation(VEGETATION)
        self.assertEqual(len(steps), 148)
        counts = {step: list(steps.values()).count(step) for step in (-1, 0, 1, None)}
        self.assertEqual(counts, {-1: 22, 0: 84, 1: 38, None: 4})
        self.assertEqual(LEVEL_NAMES[0], "very_low")


if __name__ == "__main__":
    unittest.main()
