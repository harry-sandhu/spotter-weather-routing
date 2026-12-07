from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.views import APIView


def healthz(request):
    # Deliberately does not touch geocoding/routing/weather -- a health
    # check that calls out to three rate-limited third-party services
    # would make the deploy platform's own liveness probe a source of the
    # quota exhaustion this app is already trying to protect against.
    return JsonResponse({"status": "ok"})

from . import checkpoints as ckpt
from . import risk
from .geocode import geocode
from .routing_client import RoutingError, get_routes
from .weather_client import MAX_FORECAST_HORIZON_DAYS

# How far in the past a departure_time may be before it's rejected outright
# rather than silently answered with "now" conditions mislabeled as the
# requested time's forecast.
_PAST_GRACE = timedelta(hours=1)


class PlanRouteView(APIView):
    """
    POST /api/plan-route
    Body: {"origin": str, "destination": str, "departure_time": ISO8601, "load_lb": number}
    """

    def post(self, request):
        body = request.data
        origin_text = (body.get("origin") or "").strip()
        destination_text = (body.get("destination") or "").strip()

        if not origin_text or not destination_text:
            return Response({"error": "origin and destination are required"}, status=400)

        try:
            load_lb = float(body.get("load_lb", 0))
        except (TypeError, ValueError):
            return Response({"error": "load_lb must be a number"}, status=400)
        if load_lb < 0:
            return Response({"error": "load_lb must not be negative"}, status=400)

        try:
            departure_time = datetime.fromisoformat(body.get("departure_time"))
        except (TypeError, ValueError):
            return Response({"error": "departure_time must be a valid ISO 8601 datetime"}, status=400)

        now = datetime.now(timezone.utc)
        departure_utc = departure_time if departure_time.tzinfo else departure_time.replace(tzinfo=timezone.utc)
        if departure_utc < now - _PAST_GRACE:
            return Response({"error": "departure_time must not be in the past"}, status=400)
        if departure_utc > now + timedelta(days=MAX_FORECAST_HORIZON_DAYS):
            return Response(
                {
                    "error": f"departure_time is too far out -- weather forecasts are only "
                    f"available up to {MAX_FORECAST_HORIZON_DAYS} days ahead."
                },
                status=400,
            )

        # Origin and destination geocoding are independent lookups -- running
        # them concurrently instead of one after another roughly halves the
        # time this step takes.
        with ThreadPoolExecutor(max_workers=2) as pool:
            origin_future = pool.submit(geocode, origin_text, settings.OPENROUTESERVICE_API_KEY)
            destination_future = pool.submit(geocode, destination_text, settings.OPENROUTESERVICE_API_KEY)

            try:
                origin = origin_future.result()
            except ValueError:
                return Response({"error": f"Could not find a location matching '{origin_text}'"}, status=400)
            except requests.RequestException:
                return Response(
                    {"error": "Geocoding service is unavailable right now. Try again shortly."}, status=503
                )

            try:
                destination = destination_future.result()
            except ValueError:
                return Response({"error": f"Could not find a location matching '{destination_text}'"}, status=400)
            except requests.RequestException:
                return Response(
                    {"error": "Geocoding service is unavailable right now. Try again shortly."}, status=503
                )

        try:
            raw_routes = get_routes(origin, destination)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=502)
        except RuntimeError as exc:
            return Response({"error": str(exc)}, status=500)
        except requests.RequestException:
            return Response({"error": "Routing service is unavailable right now. Try again shortly."}, status=503)

        if not raw_routes:
            return Response(
                {"error": "No drivable HGV route was found between these locations."}, status=404
            )

        # Each candidate route's weather lookup is independent of the others
        # -- fetching them concurrently instead of one route at a time is
        # what actually matters for latency, since a trip with 3 alternative
        # routes otherwise pays for 3 full weather round-trips back to back.
        routes = []
        try:
            with ThreadPoolExecutor(max_workers=max(1, len(raw_routes))) as pool:
                checkpoints_per_route = list(
                    pool.map(
                        lambda raw: ckpt.build_checkpoints(
                            raw["geometry"], raw["distance_miles"], raw["duration_minutes"], departure_time, load_lb
                        ),
                        raw_routes,
                    )
                )
            for raw, checkpoints in zip(raw_routes, checkpoints_per_route):
                interval = ckpt.sample_interval_miles(raw["distance_miles"])
                summary = ckpt.summarize_route(checkpoints, raw["duration_minutes"])
                routes.append(
                    {
                        "geometry": raw["geometry"],
                        "distance_miles": round(raw["distance_miles"], 1),
                        "checkpoint_interval_miles": interval,
                        "checkpoints": checkpoints,
                        "summary": summary,
                    }
                )
        except requests.RequestException:
            return Response({"error": "Weather service is unavailable right now. Try again shortly."}, status=503)

        ranked = risk.rank_routes([r["summary"] for r in routes])
        for position, idx in enumerate(ranked):
            routes[idx]["rank"] = position

        return Response(
            {
                "origin": {"query": origin_text, "lat": origin[0], "lon": origin[1]},
                "destination": {"query": destination_text, "lat": destination[0], "lon": destination[1]},
                "departure_time": departure_time.isoformat(),
                "load_lb": load_lb,
                "routes": routes,
                "recommended_route_index": ranked[0],
            }
        )
