"""
Free, keyless geocoding via Photon (photon.komoot.io), a Pelias-based
geocoder built on OpenStreetMap data.

Originally used OpenStreetMap's own Nominatim, which works fine from a
residential/local IP but actively blocks data-center egress ranges under
its bulk-usage policy (returns HTTP 629 "Unknown Error" rather than real
results) -- so every request from a host like Render, Heroku, or any other
cloud provider failed geocoding outright. Confirmed live against the
deployed backend before switching. Photon serves the same OSM data without
that block.
"""

import requests

_PHOTON_URL = "https://photon.komoot.io/api/"

# Photon (like Nominatim) blocks requests carrying the default python-requests
# User-Agent -- needs something descriptive instead.
_HEADERS = {"User-Agent": "spotter-weather-routing-takehome/1.0"}


def geocode(place: str) -> tuple[float, float]:
    resp = requests.get(
        _PHOTON_URL,
        params={"q": place, "limit": 1},
        headers=_HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    features = resp.json().get("features", [])
    if not features:
        raise ValueError(f"Could not geocode '{place}'")
    lon, lat = features[0]["geometry"]["coordinates"]
    return float(lat), float(lon)
