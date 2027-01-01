"""Regression tests for SunWEG energy units (no Home Assistant dependency)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "sunweg_custom"))
from energy import energy_kwh


class EnergyTests(unittest.TestCase):
    def test_explicit_units(self):
        for value, expected in [("500 Wh", 0.5), ("6858.9 Wh", 6.8589), ("500Wh", 0.5),
                                ("19,5 kWh", 19.5), ("8.75 MWh", 8750), ("0 Wh", 0)]:
            with self.subTest(value=value):
                self.assertAlmostEqual(energy_kwh(value), expected)

    def test_numeric_kwh(self):
        for value in (0, 19.5, 6858.9, "19.5"):
            self.assertEqual(energy_kwh(value), float(value))

    def test_invalid_readings(self):
        for value in (None, "", "500 W", "invalid", "NaN", float("inf"), -1, True):
            with self.subTest(value=value):
                self.assertIsNone(energy_kwh(value))


if __name__ == "__main__":
    unittest.main()
