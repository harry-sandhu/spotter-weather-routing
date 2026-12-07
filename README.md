# Weather-Aware Truck Routing

Spotter take-home assessment: a React + Django app that helps a truck driver
choose the safest route between two points, factoring in weather risk along
the way and the truck's load weight.

## Architecture

- **Backend** (`backend/`): Django + Django REST Framework, one endpoint
  (`POST /api/plan-route`). Stateless -- no database models beyond what
  Django itself needs to boot, every request is computed fresh.
  - **Geocoding**: [Photon](https://photon.komoot.io) (free, no API key,
    OSM-data-backed). Originally used Nominatim directly, but Nominatim
    blocks data-center egress IPs under its bulk-usage policy, which broke
    geocoding entirely once deployed (worked locally, failed on Render) --
    Photon serves the same OSM data without that restriction.
  - **Routing**: [OpenRouteService](https://openrouteservice.org) `driving-hgv`
    (heavy goods vehicle) profile, with `alternative_routes` requested so we
    get up to 3 real route options, truck-restriction-aware (not just the
    car route). **Requires a free API key** -- see Setup below.
  - **Weather**: [Open-Meteo](https://open-meteo.com) (free, no API key),
    hourly wind/rain/snowfall forecast for the next 48 hours at any
    checkpoint's coordinates.
  - **Risk logic** (`routing_app/risk.py`): implements the wind/rain/snow
    thresholds and load-weight overrides exactly as given in the assessment
    PDF. Pure functions, unit-testable without hitting any API.
  - **Checkpoint sampling** (`routing_app/checkpoints.py`): walks each
    route's polyline and drops a checkpoint every 10/25/50 miles depending
    on total trip length (see the docstring for the reasoning -- the PDF
    gives three spacings without saying which applies when).

- **Frontend** (`frontend/`): React (Vite) + Leaflet/react-leaflet.
  - Form for origin/destination/departure time/load weight.
  - Route list: all 3 options with distance, duration, severe/high risk
    mileage, a "Recommended" badge on the best one.
  - Map: all 3 routes plotted, selected route's checkpoints shown as
    color-coded risk markers with popups (wind/rain/snow/ETA), plus a
    weather heatmap across the whole route corridor.
  - A 0-48h forecast slider scrubs the heatmap and checkpoint colors
    forward in time, independent of each checkpoint's own calculated ETA --
    so you can see how conditions evolve over the full window, not just
    at the moment the truck would arrive.

## Setup

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# edit .env: set OPENROUTESERVICE_API_KEY (free signup at
# https://openrouteservice.org/dev/#/signup -- takes under a minute)
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 8000
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open the URL Vite prints (usually http://localhost:5173).

## Live deployment

- Backend: https://spotter-weather-routing-backend.onrender.com (Render,
  free tier -- the first request after idling can take ~30-60s to wake up)
- Frontend: https://spotter-weather-routing-puce.vercel.app (Vercel)

## Verified so far

- Risk classification + load overrides + route ranking: covered by a
  committed test suite (`backend/routing_app/tests/test_risk.py`, run via
  `python manage.py test routing_app`) against the exact thresholds table
  in the PDF -- boundary values for wind/rain/snow, both load-override
  branches, and the full rank_routes tiebreak chain. All pass.
- Full `/api/plan-route` pipeline (geocode -> routing -> checkpoints ->
  weather -> risk -> ranking) tested end-to-end against the real
  OpenRouteService (routing and geocoding) and Open-Meteo/met.no APIs --
  including a genuine adverse-weather scenario (real ~35mph sustained
  wind along a Great Falls, MT -> Kalispell, MT route, tied to an active
  high wind warning) confirmed rendering correctly through risk
  classification, route ranking, and the map/slider UI.
- Multi-route alternatives (ORS returns up to 3 for shorter trips; its
  alternative-routes algorithm has a ~100km limit, so longer trips
  correctly fall back to a single route rather than erroring).
- Error states return clear, specific JSON messages (bad location, no
  drivable HGV route, upstream service down) instead of raw stack traces --
  verified for each case.
- Frontend builds clean (`npm run build`), verified in a real browser:
  desktop layout, mobile layout (<720px, stacked instead of squeezed), map
  auto-fits to the route's bounds, and the forecast slider correctly
  re-colors checkpoints as you scrub hours.
- Deployed: backend on Render, frontend on Vercel, talking to each other
  over the real network with the actual deployed URLs.

## Known limitations / possible follow-ups

- ETA per checkpoint assumes constant average speed across the whole
  route, not ORS's richer per-step duration data -- documented tradeoff,
  not revisited since it wasn't worth the time against the higher-weighted
  items above.
- Checkpoint sampling interval breakpoints (<=75mi/≤300mi/else) are this
  project's own reading of the PDF's three spacings, not something the PDF
  pins down explicitly -- see `checkpoints.py`'s docstring for the
  reasoning.
- Render's free tier spins down on idle, so the very first request after
  a while can be slow (cold start) -- not a bug, just the free-tier
  tradeoff.
- Geocoding an ambiguous place name with no state/country (e.g. just
  "Springfield") silently resolves to whichever match the geocoder ranks
  first, not necessarily the one the user meant -- always include a
  state/country in origin and destination, as the form's own placeholder
  examples ("Chicago, IL") already model. A real fix would surface the
  geocoder's other candidates for the user to pick from; not built here
  since it wasn't worth the time against the higher-weighted items above.
