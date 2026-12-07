"""
Concurrency tests against a real running server (Django's
LiveServerTestCase spins up an actual threaded WSGI server in a
background thread), with geocode/routing/weather mocked out so this
exercises the real HTTP + Django request-handling stack under concurrent
load without spending a single call of the real, quota-limited ORS or
weather APIs.

Why not just fire 1000 real requests at the live Render deployment
instead: every one of those would fan out to ORS and the weather APIs
with real quota, and they'd all come from one source IP, which the
20-requests/minute anon throttle (by design) would reject almost all of
after the first 20 -- so that kind of test would mostly measure our own
abuse protection, not real multi-user capacity, while burning through
quota doing it. This gets the actual answer -- does the server fall over
under concurrent load -- for free and with zero risk.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.core.servers.basehttp import WSGIServer
from django.test import LiveServerTestCase
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from routing_app.views import PlanRouteView

# Python's test server listens with the stdlib socketserver default TCP
# accept backlog (5 connections) -- fine for normal test traffic, but a
# sudden burst of 50+ simultaneous connections overflows it and the OS
# resets the excess before Django ever sees them. That's a limit of the
# test harness's listen() call, not of Django's request handling or of
# any real deployment target (nginx/gunicorn/a real load balancer all use
# a much larger backlog) -- raise it here so this test measures what it's
# meant to measure.
WSGIServer.request_queue_size = 256


def _session():
    # Belt and suspenders: still retry a transient reset so this isn't
    # flaky on a slower machine even with the larger backlog.
    session = requests.Session()
    retry = Retry(total=10, backoff_factor=0.2, connect=10, read=10)
    session.mount("http://", HTTPAdapter(max_retries=retry))
    return session

_FAKE_ORIGIN = (41.878, -87.629)
_FAKE_DEST = (39.739, -104.990)
_FAKE_ROUTES = [{"geometry": [_FAKE_ORIGIN, _FAKE_DEST], "distance_miles": 10.0, "duration_minutes": 15.0}]


def _fake_forecast_batch(coords, start_time, hours):
    return [[{"wind_mph": 0.0, "rain_inhr": 0.0, "snow_inhr": 0.0} for _ in range(hours)] for _ in coords]


def _valid_body():
    return {
        "origin": "Chicago, IL",
        "destination": "Denver, CO",
        "departure_time": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        "load_lb": 35000,
    }


@patch("routing_app.checkpoints.get_hourly_series_batch", side_effect=_fake_forecast_batch)
@patch("routing_app.views.get_routes", return_value=_FAKE_ROUTES)
@patch("routing_app.views.geocode", return_value=_FAKE_ORIGIN)
class ConcurrencyTests(LiveServerTestCase):
    def setUp(self):
        cache.clear()

    def _post(self):
        return _session().post(
            f"{self.live_server_url}/api/plan-route",
            json=_valid_body(),
            timeout=15,
        )

    # Represents many distinct real users, each with their own per-IP
    # throttle budget in production -- throttling is tested separately
    # below, so it's disabled here to isolate the question this test is
    # actually asking: does request handling itself hold up concurrently.
    # (DRF binds `throttle_classes` on the view class at import time from
    # api_settings, so override_settings on REST_FRAMEWORK doesn't
    # retroactively change it -- patching the class attribute directly
    # does.)
    @patch.object(PlanRouteView, "throttle_classes", [])
    def test_handles_200_concurrent_requests_without_errors(self, *_mocks):
        n = 200
        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=50) as pool:
            responses = list(pool.map(lambda _: self._post(), range(n)))
        elapsed = time.monotonic() - start

        statuses = [r.status_code for r in responses]
        server_errors = [s for s in statuses if s >= 500]
        self.assertEqual(
            server_errors, [], f"{len(server_errors)}/{n} requests 500'd under concurrent load"
        )
        self.assertEqual(statuses.count(200), n, "every request should succeed with throttling disabled")
        # Generous ceiling -- this isn't a performance benchmark, just a
        # guard against the request-handling path deadlocking or
        # serializing so badly that 200 requests take minutes.
        self.assertLess(elapsed, 60, f"200 concurrent requests took {elapsed:.1f}s -- looks like it's not concurrent")

    def test_throttle_protects_the_server_under_single_ip_burst(self, *_mocks):
        # Same burst, throttling left on (the real default: 20/minute).
        # All 60 requests come from this test's one IP, so this is
        # exactly the single-abusive-client scenario the throttle exists
        # for -- expect roughly the first 20 to succeed and the rest to
        # get a clean 429, never a crash.
        n = 60
        with ThreadPoolExecutor(max_workers=20) as pool:
            responses = list(pool.map(lambda _: self._post(), range(n)))

        statuses = [r.status_code for r in responses]
        server_errors = [s for s in statuses if s >= 500]
        self.assertEqual(server_errors, [], f"{len(server_errors)}/{n} requests 500'd under a throttled burst")
        self.assertLessEqual(statuses.count(200), 20, "throttle should cap successes at the configured anon rate")
        self.assertGreater(statuses.count(429), 0, "excess requests should be cleanly throttled, not dropped")
        for r in responses:
            if r.status_code == 429:
                # DRF's default throttle response is structured JSON
                # ({"detail": "..."}), not an HTML error page or a blank
                # connection drop -- that's what the frontend's
                # `resp.json().catch(...)` error handling depends on.
                self.assertIn("detail", r.json())
