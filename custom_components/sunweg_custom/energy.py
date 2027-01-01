"""Normalize SunWEG energy values without guessing the unit of numeric fields."""
import math
import re
from datetime import datetime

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


def annual_energy_kwh(data: dict) -> float | None:
    """During January, the calendar-year total is exactly the monthly total.

    SunWEG can return the previous year's eyear after a year rollover.
    Use the plant-local reading timestamp rather than the HA host clock.
    Outside January, use the API's annual counter; a monthly reading alone
    cannot establish the year-to-date total.
    """
    reading = data.get("_ultimaleitura_dt")
    if isinstance(reading, datetime) and reading.month == 1:
        return energy_kwh(data.get("emonth"))
    return energy_kwh(data.get("eyear"))
