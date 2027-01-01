"""Normalize SunWEG energy values without guessing the unit of numeric fields."""
import math
import re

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
