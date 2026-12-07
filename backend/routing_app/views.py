from datetime import datetime

from rest_framework.response import Response
from rest_framework.views import APIView

from . import checkpoints as ckpt
from . import risk
from .geocode import geocode
from .routing_client import get_routes


class PlanRouteView(APIView):
    """
    POST /api/plan-route
    Body: {"origin": str, "destination": str, "departure_time": ISO8601, "load_lb": number}
    """

    def post(self, request):
        body = request.data
        origin_text = body.get("origin")
        destination_text = body.get("destination")
        departure_time = datetime.fromisoformat(body.get("departure_time"))
        load_lb = float(body.get("load_lb", 0))

        if not origin_text or not destination_text:
            return Response({"error": "origin and destination are required"}, status=400)

        origin = geocode(origin_text)
        destination = geocode(destination_text)
        raw_routes = get_routes(origin, destination)

        routes = []
        for raw in raw_routes:
            interval = ckpt.sample_interval_miles(raw["distance_miles"])
            checkpoints = ckpt.build_checkpoints(
                raw["geometry"], raw["distance_miles"], raw["duration_minutes"], departure_time, load_lb
            )
            summary = ckpt.summarize_route(checkpoints, interval, raw["duration_minutes"])
            routes.append(
                {
                    "geometry": raw["geometry"],
                    "distance_miles": round(raw["distance_miles"], 1),
                    "checkpoint_interval_miles": interval,
                    "checkpoints": checkpoints,
                    "summary": summary,
                }
            )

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
