"""
Edge-case tests for PlanRouteView, fully offline: geocode/get_routes/
weather are mocked so these run in milliseconds with zero cost and zero
risk to the real ORS/weather quotas, and so they're deterministic (no
"did the forecast change since I wrote this test" flakiness).
"""

import logging
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase

from routing_app.routing_client import RoutingError

# Deliberately triggering 500-and-up status codes (to test our own
# upstream-failure handling) makes Django's request logger try to log a
# traceback for each one -- which, on this Django/Python combination, hits
# an unrelated stdlib incompatibility in Django's own template Context
# copying and crashes the *test*, even though the response our view
# actually returned was correct. Silencing the logger during these tests
# avoids that false failure without touching application code; it has no
# effect on what the view itself returns.
logging.getLogger("django.request").setLevel(logging.CRITICAL)

_FAKE_ORIGIN = (41.878, -87.629)
_FAKE_DEST = (39.739, -104.990)
_FAKE_ROUTES = [
    {
        "geometry": [_FAKE_ORIGIN, _FAKE_DEST],
        "distance_miles": 10.0,
        "duration_minutes": 15.0,
    }
]


def _fake_forecast_batch(coords, start_time, hours):
    # Calm weather everywhere -- Low risk at every checkpoint/hour, so
    # these tests are about request handling, not risk classification
    # (that's covered in test_risk.py).
    return [[{"wind_mph": 0.0, "rain_inhr": 0.0, "snow_inhr": 0.0} for _ in range(hours)] for _ in coords]


def _valid_body(**overrides):
    body = {
        "origin": "Chicago, IL",
        "destination": "Denver, CO",
        "departure_time": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        "load_lb": 35000,
    }
    body.update(overrides)
    return body


@patch("routing_app.checkpoints.get_hourly_series_batch", side_effect=_fake_forecast_batch)
@patch("routing_app.views.get_routes", return_value=_FAKE_ROUTES)
@patch("routing_app.views.geocode", side_effect=lambda place, api_key: _FAKE_ORIGIN if "Chicago" in place else _FAKE_DEST)
class PlanRouteEdgeCaseTests(TestCase):
    def setUp(self):
        # AnonRateThrottle's counter lives in the default cache, which
        # persists across tests in the same process (and DRF binds
        # throttle_classes on the view at import time, so overriding the
        # REST_FRAMEWORK setting mid-test-run doesn't retroactively
        # disable it) -- clear it so each of these edge-case tests gets a
        # fresh 20/minute budget instead of tripping on earlier tests'
        # requests. Throttling itself is covered in test_concurrency.py.
        cache.clear()

    def post(self, body):
        return self.client.post("/api/plan-route", data=body, content_type="application/json")

    # -- happy path, to prove the mocks themselves are wired correctly --

    def test_valid_request_succeeds(self, *_mocks):
        resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["recommended_route_index"], 0)

    # -- missing / malformed required fields --

    def test_missing_origin(self, *_mocks):
        body = _valid_body()
        del body["origin"]
        resp = self.post(body)
        self.assertEqual(resp.status_code, 400)

    def test_blank_origin(self, *_mocks):
        resp = self.post(_valid_body(origin="   "))
        self.assertEqual(resp.status_code, 400)

    def test_missing_destination(self, *_mocks):
        body = _valid_body()
        del body["destination"]
        resp = self.post(body)
        self.assertEqual(resp.status_code, 400)

    def test_missing_departure_time(self, *_mocks):
        body = _valid_body()
        del body["departure_time"]
        resp = self.post(body)
        self.assertEqual(resp.status_code, 400)

    def test_malformed_departure_time_string(self, *_mocks):
        resp = self.post(_valid_body(departure_time="not-a-date"))
        self.assertEqual(resp.status_code, 400)

    def test_departure_time_wrong_type(self, *_mocks):
        resp = self.post(_valid_body(departure_time=12345))
        self.assertEqual(resp.status_code, 400)

    def test_departure_time_in_the_past(self, *_mocks):
        past = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
        resp = self.post(_valid_body(departure_time=past))
        self.assertEqual(resp.status_code, 400)

    def test_departure_time_just_inside_past_grace_succeeds(self, *_mocks):
        # views.py allows up to 1 hour in the past (clock skew / form lag).
        almost_past = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        resp = self.post(_valid_body(departure_time=almost_past))
        self.assertEqual(resp.status_code, 200)

    def test_departure_time_too_far_in_future(self, *_mocks):
        far_future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        resp = self.post(_valid_body(departure_time=far_future))
        self.assertEqual(resp.status_code, 400)

    def test_load_lb_missing_defaults_to_zero(self, *_mocks):
        body = _valid_body()
        del body["load_lb"]
        resp = self.post(body)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["load_lb"], 0.0)

    def test_load_lb_negative(self, *_mocks):
        resp = self.post(_valid_body(load_lb=-1))
        self.assertEqual(resp.status_code, 400)

    def test_load_lb_non_numeric(self, *_mocks):
        resp = self.post(_valid_body(load_lb="heavy"))
        self.assertEqual(resp.status_code, 400)

    def test_load_lb_as_numeric_string_is_accepted(self, *_mocks):
        # float() accepts "35000" -- a strict client sending numbers as
        # strings (easy to do by accident in JS) shouldn't be punished.
        resp = self.post(_valid_body(load_lb="35000"))
        self.assertEqual(resp.status_code, 200)

    # -- malformed request body itself --

    def test_empty_body(self, *_mocks):
        resp = self.client.post("/api/plan-route", data="{}", content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_non_json_body(self, *_mocks):
        resp = self.client.post("/api/plan-route", data="not json at all", content_type="application/json")
        self.assertIn(resp.status_code, (400, 415))

    def test_get_method_not_allowed(self, *_mocks):
        resp = self.client.get("/api/plan-route")
        self.assertEqual(resp.status_code, 405)

    def test_unexpected_extra_fields_are_ignored(self, *_mocks):
        resp = self.post(_valid_body(unexpected_field="whatever", another=123))
        self.assertEqual(resp.status_code, 200)

    # -- unusual but legitimate input --

    def test_unicode_place_names(self, *_mocks):
        resp = self.post(_valid_body(origin="Chicago, IL — 北京"))
        self.assertEqual(resp.status_code, 200)

    def test_very_long_place_name_does_not_crash(self, *_mocks):
        resp = self.post(_valid_body(origin="Chicago, IL " + "x" * 5000))
        # Whatever it decides (accept or reject), it must not 500.
        self.assertNotEqual(resp.status_code, 500)

    def test_html_like_input_is_not_executed_and_does_not_crash(self, *_mocks):
        # Not a real XSS risk server-side (it's just echoed back as JSON
        # text, and React escapes it on render), but worth a regression
        # test: the raw string should come back unexecuted and unmangled.
        payload = "<script>alert(1)</script>"
        resp = self.post(_valid_body(origin=payload))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["origin"]["query"], payload)

    def test_zero_load_lb_is_valid(self, *_mocks):
        resp = self.post(_valid_body(load_lb=0))
        self.assertEqual(resp.status_code, 200)

    # -- upstream service failures, simulated --

    def test_geocode_not_found(self, geocode_mock, *_mocks):
        geocode_mock.side_effect = ValueError("nope")
        resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 400)

    def test_geocode_service_down(self, geocode_mock, *_mocks):
        import requests

        geocode_mock.side_effect = requests.ConnectionError("refused")
        resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 503)

    def test_routing_error(self, _geocode_mock, get_routes_mock, *_mocks):
        get_routes_mock.side_effect = RoutingError("no HGV route")
        resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 502)

    def test_routing_returns_no_routes(self, _geocode_mock, get_routes_mock, *_mocks):
        get_routes_mock.return_value = []
        resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 404)

    def test_weather_service_down(self, *_mocks):
        with patch(
            "routing_app.checkpoints.get_hourly_series_batch",
            side_effect=__import__("requests").Timeout("slow"),
        ):
            resp = self.post(_valid_body())
        self.assertEqual(resp.status_code, 503)
