"""Regression tests for SunWEG energy units (no Home Assistant dependency)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "sunweg_custom"))
from energy import annual_energy_kwh, energy_kwh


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


class AnnualEnergyTests(unittest.TestCase):
    def test_january_stale_api_value(self):
        for day in (1, 31):
            reading = datetime(2027, 1, day, 12, tzinfo=timezone(timedelta(hours=-3)))
            data = {"_ultimaleitura_dt": reading, "emonth": 19.5, "eyear": 6858.9}
            self.assertEqual(annual_energy_kwh(data), 19.5)

    def test_plant_local_year_boundary(self):
        reading = datetime(2026, 12, 31, 23, tzinfo=timezone(timedelta(hours=-3)))
        self.assertEqual(annual_energy_kwh({"_ultimaleitura_dt": reading, "emonth": 300,
                                            "eyear": 6858.9}), 6858.9)

    def test_other_months_use_annual_counter(self):
        data = {"_ultimaleitura_dt": datetime(2027, 2, 1, tzinfo=timezone.utc),
                "emonth": 10, "eyear": "1.25 MWh"}
        self.assertEqual(annual_energy_kwh(data), 1250)

    def test_missing_january_month_does_not_report_previous_year(self):
        data = {"_ultimaleitura_dt": datetime(2027, 1, 1, tzinfo=timezone.utc),
                "eyear": 6858.9}
        self.assertIsNone(annual_energy_kwh(data))

    def test_missing_timestamp_uses_api_annual_counter(self):
        self.assertEqual(annual_energy_kwh({"eyear": 1250}), 1250)


if __name__ == "__main__":
    unittest.main()
