"""Safe diagnostics for the energy fields returned by SunWEG."""
from datetime import datetime, timedelta

from .api import SunWegAPIError
from .const import DOMAIN

_RAW_FIELDS = ("eday_usina", "emonth", "eyear", "etotal_usina", "ultimaleitura", "plant_tz")


async def async_get_config_entry_diagnostics(hass, entry):
    """Expose only scalar energy readings; never include credentials or plant details."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    data = runtime["coordinator"].data or {}
    history = {}
    reading = data.get("_ultimaleitura_dt")
    if isinstance(reading, datetime):
        previous = reading.replace(day=1) - timedelta(days=1)
        for period in (reading, previous):
            key = period.strftime("%Y-%m")
            try:
                result = await runtime["api"]._get_json(
                    "/usinas/graficomes",
                    params={"idusina": runtime["plant_id"], "idinversor": "",
                            "date": period.strftime("%m/%Y")},
                )
                rows = result.get("graficomes")
                history[key] = {"success": result.get("success"), "rows": [
                    {field: row.get(field) for field in ("tempoatual", "energiapordia")}
                    for row in rows if isinstance(row, dict)
                ] if isinstance(rows, list) else None}
            except SunWegAPIError:
                history[key] = {"error": "History request failed"}
    return {
        "monthly_history_probe": history,
        "raw_energy": {
            key: data.get(key) if isinstance(data.get(key), (str, int, float)) else None
            for key in _RAW_FIELDS
        }
    }
