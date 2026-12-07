"""
Weather risk classification, exactly per the assessment's thresholds table,
plus the load-weight overrides layered on top of the wind classification.
"""

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = "Low", "Moderate", "High", "Severe", "No Travel"

# Ordinal score used for averaging and for "worst of wind/rain/snow wins".
_RISK_SCORE = {LOW: 1, MODERATE: 2, HIGH: 3, SEVERE: 4, NO_TRAVEL: 5}
_SCORE_TO_RISK = {v: k for k, v in _RISK_SCORE.items()}


def classify_wind(mph: float) -> str:
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return SEVERE
    if mph >= 35:
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def classify_rain(in_per_hr: float) -> str:
    if in_per_hr > 1.00:
        return NO_TRAVEL
    if in_per_hr >= 0.50:
        return SEVERE
    if in_per_hr >= 0.25:
        return HIGH
    if in_per_hr >= 0.10:
        return MODERATE
    return LOW


def classify_snow(in_per_hr: float) -> str:
    if in_per_hr > 3.0:
        return NO_TRAVEL
    if in_per_hr >= 2.0:
        return SEVERE
    if in_per_hr >= 1.0:
        return HIGH
    if in_per_hr >= 0.5:
        return MODERATE
    return LOW


def apply_load_overrides(wind_mph: float, wind_risk: str, load_lb: float) -> str:
    """
    The wind >=55 case is already covered by classify_wind's own No Travel
    band, so the two load-specific overrides are the only ones that can
    actually change the result here: they upgrade an otherwise-lower wind
    risk once the load is heavy enough that the truck can't safely handle
    the same wind a lighter load could.
    """
    if wind_mph >= 45 and load_lb > 30000:
        return NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > 40000:
        return SEVERE
    return wind_risk


def classify_checkpoint(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> dict:
    """Returns the per-hazard risk levels plus the combined (worst-of) risk."""
    wind_risk = apply_load_overrides(wind_mph, classify_wind(wind_mph), load_lb)
    rain_risk = classify_rain(rain_in_hr)
    snow_risk = classify_snow(snow_in_hr)
    combined_score = max(_RISK_SCORE[wind_risk], _RISK_SCORE[rain_risk], _RISK_SCORE[snow_risk])
    return {
        "wind_risk": wind_risk,
        "rain_risk": rain_risk,
        "snow_risk": snow_risk,
        "risk": _SCORE_TO_RISK[combined_score],
        "risk_score": combined_score,
    }


def rank_routes(route_summaries: list[dict]) -> list[int]:
    """
    Returns route indices ordered best-first, per the spec's tiebreak chain:
    fewest Severe miles -> fewest High miles -> lowest average risk ->
    shortest travel time. A route with any No Travel checkpoint is pushed
    to the back regardless of the other numbers -- no amount of "fewest
    severe miles elsewhere" makes a route with an impassable segment usable.
    """
    def sort_key(idx: int) -> tuple:
        s = route_summaries[idx]
        return (
            1 if s["no_travel"] else 0,
            s["severe_miles"],
            s["high_miles"],
            s["avg_risk_score"],
            s["duration_minutes"],
        )

    return sorted(range(len(route_summaries)), key=sort_key)
