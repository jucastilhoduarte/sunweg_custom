"""Safe diagnostics for the energy fields returned by SunWEG."""
from .const import DOMAIN

_RAW_FIELDS = ("eday_usina", "emonth", "eyear", "etotal_usina", "ultimaleitura", "plant_tz")


async def async_get_config_entry_diagnostics(hass, entry):
    """Expose only scalar energy readings; never include credentials or plant details."""
    data = hass.data[DOMAIN][entry.entry_id]["coordinator"].data or {}
    return {
        "raw_energy": {
            key: data.get(key) if isinstance(data.get(key), (str, int, float)) else None
            for key in _RAW_FIELDS
        }
    }
