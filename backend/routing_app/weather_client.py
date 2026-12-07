"""
Hourly weather forecast via Open-Meteo (open-meteo.com) -- free, no API
key, and it already reports rain/snowfall as separate hourly rates in the
exact units (mph, in/hr) the risk table uses, so no unit conversion needed
beyond what the API call itself specifies.
"""

from datetime import datetime, timedelta, timezone

import requests

_OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# How far out we fetch, to cover the full 0-48h heatmap slider range
# regardless of exactly when within the current day the request happens.
_FORECAST_DAYS = 3


def get_hourly_series(lat: float, lon: float, start_time: datetime, hours: int = 49) -> list[dict]:
    """
    Returns `hours` consecutive hourly points starting at (or just before)
    `start_time`, each: {"hour_offset", "time" (ISO UTC), "wind_mph",
    "rain_inhr", "snow_inhr"}.
    """
    resp = requests.get(
        _OPEN_METEO_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "forecast_days": _FORECAST_DAYS,
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()["hourly"]

    times = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in data["time"]]
    start_time = start_time.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)

    # Open-Meteo returns one row per hour starting at local midnight, so we
    # just find the row matching our rounded-down start hour and slice forward.
    try:
        start_idx = times.index(start_time)
    except ValueError:
        # start_time is before the forecast window (e.g. "now" rounded oddly) --
        # clamp to the first available hour rather than erroring out.
        start_idx = 0

    series = []
    for i in range(hours):
        idx = min(start_idx + i, len(times) - 1)
        series.append(
            {
                "hour_offset": i,
                "time": times[idx].isoformat(),
                "wind_mph": data["wind_speed_10m"][idx],
                "rain_inhr": data["rain"][idx],
                "snow_inhr": data["snowfall"][idx],
            }
        )
    return series
