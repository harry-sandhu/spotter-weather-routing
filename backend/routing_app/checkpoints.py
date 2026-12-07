"""
Turns a route's raw polyline into evenly-spaced mile-marker checkpoints,
each with an ETA, a full 0-48h weather forecast series (for the heatmap
slider), and a point-in-time risk classification at that ETA (for the
route-level severe/high-mile tallies).
"""

import math
from datetime import datetime, timedelta

from . import risk
from .weather_client import get_hourly_series_batch

METERS_PER_MILE = 1609.34


def _haversine_miles(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, [p1[0], p1[1], p2[0], p2[1]])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    earth_radius_miles = 3958.8
    return 2 * earth_radius_miles * math.asin(math.sqrt(a))


def sample_interval_miles(total_distance_miles: float) -> float:
    """
    The spec gives three spacings (10/25/50 mi) without saying when each
    applies. We read it as resolution scaling with trip length -- a short
    haul gets checked every 10 miles since there's little room to react,
    while a long haul samples every 50 miles since checking every 10 miles
    over 1000 miles would be hundreds of redundant, near-identical
    checkpoints for no extra decision-making value.
    """
    if total_distance_miles <= 75:
        return 10
    if total_distance_miles <= 300:
        return 25
    return 50


def build_checkpoints(
    geometry: list[tuple[float, float]],
    total_distance_miles: float,
    total_duration_minutes: float,
    departure_time: datetime,
    load_lb: float,
) -> list[dict]:
    interval = sample_interval_miles(total_distance_miles)
    mile_marks = []
    m = 0.0
    while m < total_distance_miles:
        mile_marks.append(m)
        m += interval
    mile_marks.append(total_distance_miles)  # always include the destination

    # Walk the polyline once, accumulating distance, to locate each mile mark.
    locations = []
    seg_idx = 0
    cum = 0.0
    for mile in mile_marks:
        while seg_idx < len(geometry) - 1:
            seg_len = _haversine_miles(geometry[seg_idx], geometry[seg_idx + 1])
            if cum + seg_len >= mile or seg_idx == len(geometry) - 2:
                frac = 0 if seg_len == 0 else (mile - cum) / seg_len
                frac = min(max(frac, 0), 1)
                lat = geometry[seg_idx][0] + frac * (geometry[seg_idx + 1][0] - geometry[seg_idx][0])
                lon = geometry[seg_idx][1] + frac * (geometry[seg_idx + 1][1] - geometry[seg_idx][1])
                break
            cum += seg_len
            seg_idx += 1
        else:
            lat, lon = geometry[-1]
        locations.append((mile, lat, lon))

    # One batched weather request for every checkpoint on this route, rather
    # than one request per checkpoint -- cuts API calls way down and avoids
    # tripping Open-Meteo's free-tier rate limit on longer routes.
    forecast_series_per_checkpoint = get_hourly_series_batch(
        [(lat, lon) for _, lat, lon in locations], departure_time, hours=49
    )

    checkpoints = []
    for (mile, lat, lon), forecast_series in zip(locations, forecast_series_per_checkpoint):
        # Constant-average-speed assumption: good enough for ETA purposes
        # without needing step-by-step leg durations from the routing API.
        eta = departure_time + timedelta(
            minutes=total_duration_minutes * (mile / total_distance_miles if total_distance_miles else 0)
        )
        hour_offset_at_eta = round((eta - departure_time).total_seconds() / 3600)
        hour_offset_at_eta = max(0, min(hour_offset_at_eta, 48))

        point = forecast_series[hour_offset_at_eta]
        classification = risk.classify_checkpoint(point["wind_mph"], point["rain_inhr"], point["snow_inhr"], load_lb)

        for hour in forecast_series:
            hour.update(
                risk.classify_checkpoint(hour["wind_mph"], hour["rain_inhr"], hour["snow_inhr"], load_lb)
            )

        checkpoints.append(
            {
                "mile": round(mile, 1),
                "lat": lat,
                "lon": lon,
                "eta": eta.isoformat(),
                "wind_mph": point["wind_mph"],
                "rain_inhr": point["rain_inhr"],
                "snow_inhr": point["snow_inhr"],
                **classification,
                "forecast_series": forecast_series,
            }
        )
    return checkpoints


def summarize_route(checkpoints: list[dict], duration_minutes: float) -> dict:
    # Each checkpoint's "share" of the route is the stretch from the
    # previous checkpoint up to itself, not a flat interval -- the last
    # checkpoint (always the destination, appended in build_checkpoints
    # even when it falls short of a full interval) otherwise gets
    # over-credited with a full interval's worth of miles it doesn't
    # actually cover, which can skew severe/high mile tallies enough to
    # change route ranking.
    segment_miles = []
    prev_mile = 0.0
    for c in checkpoints:
        segment_miles.append(c["mile"] - prev_mile)
        prev_mile = c["mile"]

    severe_miles = sum(seg for seg, c in zip(segment_miles, checkpoints) if c["risk"] == risk.SEVERE)
    high_miles = sum(seg for seg, c in zip(segment_miles, checkpoints) if c["risk"] == risk.HIGH)
    no_travel = any(c["risk"] == risk.NO_TRAVEL for c in checkpoints)
    avg_risk_score = sum(c["risk_score"] for c in checkpoints) / len(checkpoints) if checkpoints else 0
    return {
        "severe_miles": round(severe_miles, 1),
        "high_miles": round(high_miles, 1),
        "no_travel": no_travel,
        "avg_risk_score": round(avg_risk_score, 2),
        "duration_minutes": round(duration_minutes, 1),
    }
