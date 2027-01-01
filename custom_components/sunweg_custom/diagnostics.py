"""Safe diagnostics for the energy fields returned by SunWEG."""
from .const import DOMAIN

_RAW_FIELDS = ("eday_usina", "emonth", "eyear", "etotal_usina", "ultimaleitura", "plant_tz")


async def async_get_config_entry_diagnostics(hass, entry):
    """Expose only scalar energy readings; never include credentials or plant details."""
    data = hass.data[DOMAIN][entry.entry_id]["coordinator"].data or {}
    return {
        "annual_energy_kwh": data.get("_annual_energy_kwh"),
        "annual_history_months": data.get("_annual_history_months", {}),
        "annual_history_stale_months": data.get("_annual_history_stale_months", []),
        "raw_energy": {
            key: data.get(key) if isinstance(data.get(key), (str, int, float)) else None
            for key in _RAW_FIELDS
        }
    }
