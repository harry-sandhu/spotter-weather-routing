"""
Geocoding via OpenRouteService's hosted Pelias instance (api.heigit.org),
authenticated with the same ORS API key already used for routing.

History: originally used OpenStreetMap's own Nominatim, which works fine
from a residential/local IP but actively blocks data-center egress ranges
under its bulk-usage policy (HTTP 629 "Unknown Error"). Switched to Photon
(photon.komoot.io), a free keyless Pelias instance -- that worked for a
while, but it too started refusing connections from Render's egress IPs
(confirmed live: requests that succeeded from a local/residential IP got
"Connection refused" from the deployed backend). Both are free anonymous
services that can start blocking cloud ranges at any time with no notice.
ORS's own geocoder is keyed the same way as its routing API, which is a
paid-tier-backed service -- much less likely to silently block the exact
cloud providers paying customers run on.
"""

import requests

_ORS_GEOCODE_URL = "https://api.heigit.org/pelias/v1/search"


def geocode(place: str, api_key: str) -> tuple[float, float]:
    resp = requests.get(
        _ORS_GEOCODE_URL,
        params={"text": place, "size": 1, "api_key": api_key},
        timeout=10,
    )
    resp.raise_for_status()
    features = resp.json().get("features", [])
    if not features:
        raise ValueError(f"Could not geocode '{place}'")
    lon, lat = features[0]["geometry"]["coordinates"]
    return float(lat), float(lon)
