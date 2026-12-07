"""
Hourly weather forecast, primarily via Open-Meteo (open-meteo.com) -- free,
no API key, and it already reports rain/snowfall as separate hourly rates
in the exact units (mph, in/hr) the risk table uses, so no unit conversion
is needed beyond what the API call itself specifies.

Falls back to MET Norway's Locationforecast API (api.met.no) when
Open-Meteo is rate-limited. Open-Meteo's free tier is a *shared* daily
quota per source IP, and a popular PaaS's shared egress IPs (Render,
Heroku, etc.) can have that quota exhausted by other tenants entirely
unrelated to this app's own traffic -- confirmed happening against the
deployed backend. met.no is free, keyless, and not IP-blocked the same
way, but it only reports combined precipitation (no separate rain/snow
amounts), so the fallback infers the split from its weather-symbol code --
an approximation Open-Meteo doesn't need. This only matters when the
primary provider is down.
"""

from datetime import datetime, timedelta, timezone

import requests

_OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
_METNO_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"

# met.no asks every caller to identify itself with a descriptive User-Agent
# (no key needed, unlike Open-Meteo, but this is a hard requirement of
# their usage policy -- an unidentified client gets blocked).
_METNO_HEADERS = {"User-Agent": "spotter-weather-routing-takehome (github.com/harry-sandhu)"}

# How far out we fetch. Open-Meteo's free tier supports up to 16 days --
# fetching the full window (not just enough for the 48h heatmap slider)
# means a departure_time days out still gets a real forecast for its own
# checkpoints, instead of silently falling outside the window and getting
# clamped to "now" data mislabeled with the real future ETA. views.py
# separately rejects departure_time beyond this horizon outright, since a
# trip request further out than this has no real forecast to fall back to.
_FORECAST_DAYS = 16
MAX_FORECAST_HORIZON_DAYS = _FORECAST_DAYS

MPS_TO_MPH = 2.23694
MM_TO_INCH = 1 / 25.4


def _build_series(data: dict, start_time: datetime, hours: int) -> list[dict]:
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


def _get_open_meteo_batch(coords: list[tuple[float, float]], start_time: datetime, hours: int) -> list[list[dict]]:
    resp = requests.get(
        _OPEN_METEO_URL,
        params={
            "latitude": ",".join(str(lat) for lat, _ in coords),
            "longitude": ",".join(str(lon) for _, lon in coords),
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "forecast_days": _FORECAST_DAYS,
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    # Open-Meteo returns a bare object for a single location but a list for
    # multiple -- normalize to always work with a list.
    per_location = data if isinstance(data, list) else [data]
    return [_build_series(loc["hourly"], start_time, hours) for loc in per_location]


def _metno_single(lat: float, lon: float, start_time: datetime, hours: int) -> list[dict]:
    resp = requests.get(
        _METNO_URL,
        params={"lat": round(lat, 4), "lon": round(lon, 4)},
        headers=_METNO_HEADERS,
        timeout=15,
    )
    resp.raise_for_status()
    timeseries = resp.json()["properties"]["timeseries"]

    by_time = {}
    for entry in timeseries:
        t = datetime.fromisoformat(entry["time"].replace("Z", "+00:00"))
        instant = entry["data"]["instant"]["details"]
        # met.no only gives next_1_hours for roughly the first 2.5 days;
        # beyond that it switches to 6-hourly blocks only. Falling straight
        # to 0 precipitation past that point would silently classify a real
        # storm as clear weather, so fall back to next_6_hours (dividing its
        # accumulated total by 6 for an approximate hourly rate) rather than
        # treating "no next_1_hours entry" as "no precipitation".
        next_hour = entry["data"].get("next_1_hours")
        next_six = entry["data"].get("next_6_hours")
        if next_hour:
            precip_mm = next_hour["details"].get("precipitation_amount", 0.0)
            symbol = next_hour["summary"].get("symbol_code", "")
        elif next_six:
            precip_mm = next_six["details"].get("precipitation_amount", 0.0) / 6
            symbol = next_six["summary"].get("symbol_code", "")
        else:
            precip_mm = 0.0
            symbol = ""
        # met.no gives one combined precipitation amount, not separate
        # rain/snow like Open-Meteo -- infer the split from its symbol code
        # (e.g. "snow", "sleet", "rain") since that's all it exposes.
        if "snow" in symbol:
            rain_mm, snow_mm = 0.0, precip_mm
        elif "sleet" in symbol:
            rain_mm, snow_mm = precip_mm / 2, precip_mm / 2
        else:
            rain_mm, snow_mm = precip_mm, 0.0
        by_time[t] = {
            "wind_mph": instant["wind_speed"] * MPS_TO_MPH,
            "rain_inhr": rain_mm * MM_TO_INCH,
            "snow_inhr": snow_mm * MM_TO_INCH,
        }

    sorted_times = sorted(by_time)
    start_time = start_time.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start_idx = next((i for i, t in enumerate(sorted_times) if t >= start_time), 0)

    series = []
    for i in range(hours):
        idx = min(start_idx + i, len(sorted_times) - 1)
        t = sorted_times[idx]
        series.append({"hour_offset": i, "time": t.isoformat(), **by_time[t]})
    return series


def get_hourly_series_batch(
    coords: list[tuple[float, float]], start_time: datetime, hours: int = 49
) -> list[list[dict]]:
    """
    Returns one 0..hours-1 forecast series per input (lat, lon) coordinate,
    in the same order. Tries Open-Meteo first (one batched request for all
    coordinates); falls back to met.no (one request per coordinate -- it
    doesn't support batching) if Open-Meteo is rate-limited.
    """
    if not coords:
        return []

    try:
        return _get_open_meteo_batch(coords, start_time, hours)
    except requests.HTTPError as exc:
        # Any failure *response* from Open-Meteo (rate-limited, momentarily
        # down, etc.) falls back to met.no rather than only the 429 case --
        # a 5xx from an overloaded free service is just as real a reason to
        # fall back as a 429 is. A 4xx that isn't a rate limit (bad request,
        # etc.) is a real error worth surfacing, not something met.no would
        # fix either, so that re-raises instead of falling back.
        status = exc.response.status_code if exc.response is not None else None
        if status is not None and status < 500 and status != 429:
            raise
        return [_metno_single(lat, lon, start_time, hours) for lat, lon in coords]
    except requests.RequestException:
        # Anything that never got as far as a response at all -- a timeout,
        # DNS failure, connection refused -- is just as real a reason to
        # fall back as an explicit error status; only catching HTTPError
        # here would let the single most common real-world failure mode
        # (a slow/unreachable host) skip the fallback entirely.
        return [_metno_single(lat, lon, start_time, hours) for lat, lon in coords]


def get_hourly_series(lat: float, lon: float, start_time: datetime, hours: int = 49) -> list[dict]:
    """Single-point convenience wrapper around get_hourly_series_batch."""
    return get_hourly_series_batch([(lat, lon)], start_time, hours)[0]
