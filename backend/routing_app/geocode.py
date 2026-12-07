"""Free, keyless geocoding via OpenStreetMap's Nominatim."""

import requests

_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# Nominatim's usage policy requires a descriptive User-Agent and asks
# callers not to hammer it -- fine for a take-home's single lookups.
_HEADERS = {"User-Agent": "spotter-weather-routing-takehome/1.0"}


def geocode(place: str) -> tuple[float, float]:
    resp = requests.get(
        _NOMINATIM_URL,
        params={"q": place, "format": "json", "limit": 1},
        headers=_HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    try:
        results = resp.json()
    except ValueError:
        raise ValueError(f"DEBUG non-JSON status={resp.status_code} headers={dict(resp.headers)} body={resp.text[:500]!r}")
    if not results:
        raise ValueError(f"Could not geocode '{place}' DEBUG status={resp.status_code} body={resp.text[:300]!r}")
    return float(results[0]["lat"]), float(results[0]["lon"])
