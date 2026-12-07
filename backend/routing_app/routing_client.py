"""
Route generation via OpenRouteService (openrouteservice.org, free tier,
requires an API key -- see backend/.env.example). Uses the driving-hgv
(heavy goods vehicle) profile rather than plain driving-car, since this is
truck routing: it accounts for truck-restricted roads, bridge heights,
etc., which a generic car profile would route straight through.
"""

import os

import requests

_ORS_URL = "https://api.openrouteservice.org/v2/directions/driving-hgv/geojson"

METERS_PER_MILE = 1609.34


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

    body = {
        # ORS wants [lon, lat], the opposite of how we pass lat/lon everywhere else.
        "coordinates": [[origin[1], origin[0]], [destination[1], destination[0]]],
        "alternative_routes": {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6},
    }
    resp = requests.post(
        _ORS_URL,
        json=body,
        headers={"Authorization": api_key, "Content-Type": "application/json"},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()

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
