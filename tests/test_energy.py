"""Regression tests for SunWEG energy units (no Home Assistant dependency)."""
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from calendar import monthrange
from unittest.mock import AsyncMock, patch
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "sunweg_custom"))
from energy import AnnualHistory, annual_energy_kwh, energy_kwh, monthly_history_kwh, plant_local_date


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


def history(year, month, value=1, count=None):
    return {"success": True, "graficomes": [
        {"tempoatual": f"{year}-{month:02d}-{day:02d}", "energiapordia": value,
         "prognostico": 9999}
        for day in range(1, (count or monthrange(year, month)[1]) + 1)
    ]}


class MonthlyHistoryTests(unittest.TestCase):
    def test_endpoint_response_formats(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" /
                              "monthly_history.json").read_text())
        self.assertAlmostEqual(monthly_history_kwh(fixture["2026-12"], 2026, 12), 496)
        self.assertEqual(monthly_history_kwh(fixture["2027-01"], 2027, 1, 1), 12.3)

    def test_leap_year_and_explicit_units(self):
        self.assertAlmostEqual(monthly_history_kwh(history(2028, 2, "500 Wh"), 2028, 2), 14.5)
        self.assertEqual(monthly_history_kwh(history(2027, 2), 2027, 2), 28)

    def test_future_days_and_forecasts_are_ignored(self):
        self.assertEqual(monthly_history_kwh(history(2027, 1, 42), 2027, 1, 2), 84)

    def test_wrong_month_missing_day_duplicate_invalid_failed_response(self):
        for payload in (history(2026, 1), history(2027, 1, count=30),
                        history(2027, 1, -1), history(2027, 1, None),
                        {"success": False}, {"success": True, "graficomes": []}, None):
            with self.subTest(payload=payload):
                self.assertIsNone(monthly_history_kwh(payload, 2027, 1))
        duplicate = history(2027, 1)
        duplicate["graficomes"][1] = duplicate["graficomes"][0]
        self.assertIsNone(monthly_history_kwh(duplicate, 2027, 1))

    def test_explicit_zero_is_valid(self):
        self.assertEqual(monthly_history_kwh(history(2027, 1, 0), 2027, 1), 0)

    def test_plant_local_boundary(self):
        now = datetime(2027, 1, 1, 2, 30, tzinfo=timezone.utc)
        self.assertEqual(plant_local_date(-3, now), date(2026, 12, 31))
        self.assertEqual(plant_local_date(0, now), date(2027, 1, 1))
        self.assertEqual(plant_local_date("-3", now), date(2026, 12, 31))
        for invalid in (None, True, 1.5, 99, "invalid"):
            self.assertIsNone(plant_local_date(invalid, now))


class AnnualHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_january_ignores_stale_eyear(self):
        tracker = AnnualHistory()
        fetch = AsyncMock(return_value=history(2027, 1, 23.6))
        total = await tracker.async_update(date(2027, 1, 1), fetch)
        self.assertEqual(annual_energy_kwh({"_annual_energy_kwh": total, "eyear": 6858.9}), 23.6)
        fetch.assert_awaited_once_with(2027, 1)
        self.assertIsNone(annual_energy_kwh({"eyear": 6858.9}))

    async def test_february_and_restart_rebuild_from_api(self):
        async def fetch(year, month):
            return history(year, month, 10 if month == 1 else 2)
        for tracker in (AnnualHistory(), AnnualHistory()):
            self.assertEqual(await tracker.async_update(date(2027, 2, 3), fetch), 316)
            self.assertEqual(tracker.monthly_totals, {"2027-02": 6, "2027-01": 310})

    async def test_december_sums_all_twelve_months(self):
        async def fetch(year, month):
            return history(year, month)
        tracker = AnnualHistory()
        self.assertEqual(await tracker.async_update(date(2028, 12, 31), fetch), 366)

    async def test_cache_and_rollover(self):
        tracker = AnnualHistory()
        fetch = AsyncMock(side_effect=lambda year, month: history(year, month))
        self.assertEqual(await tracker.async_update(date(2027, 2, 1), fetch), 32)
        fetch.reset_mock()
        self.assertEqual(await tracker.async_update(date(2027, 2, 2), fetch), 33)
        fetch.assert_awaited_once_with(2027, 2)
        fetch.reset_mock()
        self.assertEqual(await tracker.async_update(date(2028, 1, 1), fetch), 1)
        fetch.assert_awaited_once_with(2028, 1)
        self.assertEqual(tracker.monthly_totals, {"2028-01": 1})

    async def test_incomplete_month_and_recovery(self):
        tracker = AnnualHistory()
        async def incomplete(year, month):
            return history(year, month, count=1)
        self.assertIsNone(await tracker.async_update(date(2027, 2, 1), incomplete))
        async def complete(year, month):
            return history(year, month)
        self.assertEqual(await tracker.async_update(date(2027, 2, 1), complete), 32)

    async def test_failed_revalidation_keeps_only_verified_closed_month(self):
        tracker = AnnualHistory()
        async def complete(year, month):
            return history(year, month)
        with patch("energy.monotonic", return_value=0):
            self.assertEqual(await tracker.async_update(date(2027, 2, 1), complete), 32)
        async def failed_closed(year, month):
            return None if month == 1 else history(year, month)
        with patch("energy.monotonic", return_value=86401):
            self.assertEqual(await tracker.async_update(date(2027, 2, 2), failed_closed), 33)
            self.assertEqual(tracker.stale_months, ["2027-01"])
        async def unavailable(year, month):
            raise TimeoutError()
        self.assertIsNone(await tracker.async_update(date(2027, 2, 3), unavailable))


if __name__ == "__main__":
    unittest.main()
