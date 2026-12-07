"""
Route generation via OpenRouteService (openrouteservice.org, free tier,
requires an API key -- see backend/.env.example). Uses the driving-hgv
(heavy goods vehicle) profile rather than plain driving-car, since this is
truck routing: it accounts for truck-restricted roads, bridge heights,
etc., which a generic car profile would route straight through.
"""

import os

import requests

# ORS moved its API off api.openrouteservice.org to api.heigit.org in late
# 2026 (the old host now returns 410 Gone with a deprecation notice) -- this
# is the current URL as of this writing.
_ORS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"

METERS_PER_MILE = 1609.34

# ORS's alternative-routes algorithm rejects any request whose route would
# be longer than ~100km, with this error code -- for longer trips we fall
# back to requesting a single route instead of erroring out.
_ALTERNATIVE_ROUTES_LIMIT_CODE = 2004


class RoutingError(Exception):
    """Raised when ORS can't produce a route (no HGV-drivable path, bad request, etc.)."""


def get_routes(
    origin: tuple[float, float],
    destination: tuple[float, float],
    api_key: str | None = None,
) -> list[dict]:
    """
    origin/destination are (lat, lon). Returns up to 3 routes, each as
    {"geometry": [(lat, lon), ...], "distance_miles": float, "duration_minutes": float}.
    """
    api_key = api_key or os.environ.get("OPENROUTESERVICE_API_KEY", "")
    if not api_key:
        raise RuntimeError(
            "OPENROUTESERVICE_API_KEY is not set. Get a free key at "
            "https://openrouteservice.org/dev/#/signup and put it in backend/.env"
        )

    coordinates = [[origin[1], origin[0]], [destination[1], destination[0]]]
    data = _request_directions(
        coordinates,
        api_key,
        want_alternatives=True,
    )
    if data is None:
        # Straight-line distance exceeded the alternative-routes limit --
        # retry for a single route instead.
        data = _request_directions(coordinates, api_key, want_alternatives=False)

    routes = []
    for feature in data["features"]:
        coords = feature["geometry"]["coordinates"]  # [[lon, lat], ...]
        summary = feature["properties"]["summary"]
        routes.append(
            {
                "geometry": [(lat, lon) for lon, lat in coords],
                "distance_miles": summary["distance"] / METERS_PER_MILE,
                "duration_minutes": summary["duration"] / 60,
            }
        )
    return routes


def _request_directions(coordinates, api_key, want_alternatives: bool):
    """
    Returns the parsed GeoJSON response, or None if `want_alternatives` was
    true and ORS rejected the request for exceeding its alternative-routes
    distance limit (the caller should retry with want_alternatives=False).
    Raises RoutingError for any other failure (no HGV route exists, bad
    coordinates, etc).
    """
    body = {
        # ORS wants [lon, lat], the opposite of how we pass lat/lon everywhere else.
        "coordinates": coordinates,
    }
    if want_alternatives:
        body["alternative_routes"] = {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6}

    resp = requests.post(
        _ORS_URL,
        json=body,
        headers={"Authorization": api_key, "Content-Type": "application/json"},
        timeout=20,
    )

    if resp.status_code == 400 and want_alternatives:
        try:
            error_code = resp.json().get("error", {}).get("code")
        except ValueError:
            error_code = None
        if error_code == _ALTERNATIVE_ROUTES_LIMIT_CODE:
            return None

    if not resp.ok:
        try:
            message = resp.json()["error"]["message"]
        except (ValueError, KeyError):
            message = resp.text[:200]
        raise RoutingError(f"Could not find an HGV route: {message}")

    return resp.json()
