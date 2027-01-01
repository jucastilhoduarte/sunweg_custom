"""Normalize SunWEG energy values without guessing the unit of numeric fields."""
import math
import re
from datetime import date, datetime, timedelta, timezone
from calendar import monthrange
from email.utils import parsedate_to_datetime
import asyncio
import logging
from time import monotonic
from collections.abc import Awaitable, Callable

_ENERGY_MULTIPLIERS = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}
_ENERGY_PATTERN = re.compile(r"\s*([+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))\s*([a-zA-Z]+)?\s*")


def energy_kwh(value: object) -> float | None:
    """Convert explicit Wh/kWh/MWh; unitless API energy values are kWh."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str):
        match = _ENERGY_PATTERN.fullmatch(value)
        if not match:
            return None
        number, unit = match.groups()
        multiplier = _ENERGY_MULTIPLIERS.get((unit or "kWh").lower())
        if multiplier is None:
            return None
        result = float(number.replace(",", ".")) * multiplier
    else:
        return None
    return result if math.isfinite(result) and result >= 0 else None


_LOGGER = logging.getLogger(__name__)
HISTORY_REFRESH_SECONDS = 86400
HISTORY_REQUEST_TIMEOUT = 8
HISTORY_UPDATE_BUDGET = 20


def plant_local_date(offset: object, now: datetime | None = None) -> date | None:
    """Use the API's explicit UTC offset; missing offsets are not assumed UTC."""
    if isinstance(offset, bool) or not isinstance(offset, (int, str)):
        return None
    try:
        tz = timezone(timedelta(hours=int(offset)))
    except (TypeError, ValueError, OverflowError):
        return None
    return (now or datetime.now(timezone.utc)).astimezone(tz).date()


def monthly_history_kwh(payload: object, year: int, month: int,
                        through_day: int | None = None) -> float | None:
    """Sum real daily production for a calendar month; never sum forecasts.

    Dates are plant-local calendar labels even when the API appends GMT.
    The live API uses both ISO dates and RFC-style timestamps. Missing,
    duplicate, foreign-month or invalid daily rows cannot establish a total.
    """
    last_day = monthrange(year, month)[1]
    if through_day is None:
        through_day = last_day
    if not 1 <= through_day <= last_day:
        return None
    if not isinstance(payload, dict) or payload.get("success") is not True:
        return None
    rows = payload.get("graficomes")
    if not isinstance(rows, list):
        return None
    seen = {}
    for row in rows:
        if not isinstance(row, dict):
            return None
        label = row.get("tempoatual")
        if not isinstance(label, str):
            return None
        try:
            day = date.fromisoformat(label)
        except ValueError:
            try:
                day = parsedate_to_datetime(label).date()
            except (ValueError, TypeError, OverflowError, AttributeError):
                return None
        if (day.year, day.month) != (year, month) or day.day in seen:
            return None
        if day.day > through_day:
            # The current-month endpoint includes zero-filled future days.
            # Never use their values as actual production.
            seen[day.day] = None
            continue
        value = energy_kwh(row.get("energiapordia"))
        if value is None:
            return None
        seen[day.day] = value
    if not all(day in seen for day in range(1, through_day + 1)):
        return None
    return math.fsum(seen[day] for day in range(1, through_day + 1))


class AnnualHistory:
    """Rebuild the year from API history, caching only verified closed months."""

    def __init__(self):
        self._year: int | None = None
        self._cache: dict[int, tuple[float, float]] = {}
        self.monthly_totals: dict[str, float | None] = {}
        self.stale_months: list[str] = []

    async def async_update(
        self, today: date, fetch: Callable[[int, int], Awaitable[object]]
    ) -> float | None:
        if self._year != today.year:
            self._cache.clear()
            self._year = today.year
        self.monthly_totals = {}
        self.stale_months = []
        deadline = monotonic() + HISTORY_UPDATE_BUDGET

        async def read_month(month: int, through: int | None) -> float | None:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return None
            try:
                async with asyncio.timeout(min(remaining, HISTORY_REQUEST_TIMEOUT)):
                    payload = await fetch(today.year, month)
            except TimeoutError:
                _LOGGER.debug("SunWEG monthly history request timed out")
                return None
            return monthly_history_kwh(payload, today.year, month, through)

        # Fetch the active month first; never trust eyear or future chart values.
        current = await read_month(today.month, today.day)
        self.monthly_totals[f"{today.year}-{today.month:02d}"] = current

        # Prioritize months without a verified total over periodic revalidation.
        months = sorted(range(1, today.month), key=lambda month: month in self._cache)
        for month in months:
            label = f"{today.year}-{month:02d}"
            cached = self._cache.get(month)
            if cached is None or monotonic() - cached[1] >= HISTORY_REFRESH_SECONDS:
                value = await read_month(month, None)
                if value is not None:
                    cached = self._cache[month] = (value, monotonic())
                elif cached is not None:
                    self.stale_months.append(label)
            self.monthly_totals[label] = cached[0] if cached is not None else None

        if any(value is None for value in self.monthly_totals.values()):
            return None
        return math.fsum(self.monthly_totals.values())


def annual_energy_kwh(data: dict) -> float | None:
    """Expose only the verified calendar-year sum, never the raw eyear."""
    return energy_kwh(data.get("_annual_energy_kwh"))
