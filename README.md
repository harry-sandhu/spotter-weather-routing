# Weather-Aware Truck Routing

Spotter take-home assessment: a React + Django app that helps a truck driver
choose the safest route between two points, factoring in weather risk along
the way and the truck's load weight.

## Architecture

- **Backend** (`backend/`): Django + Django REST Framework, one endpoint
  (`POST /api/plan-route`). Stateless -- no database models beyond what
  Django itself needs to boot, every request is computed fresh.
  - **Geocoding**: OpenStreetMap Nominatim (free, no API key).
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

## Verified so far

- Risk classification + load overrides + route ranking: unit-tested
  directly against the thresholds table in the PDF, all pass.
- Geocoding (Nominatim) and weather (Open-Meteo): tested live, both work
  with no key needed.
- Full `/api/plan-route` pipeline (geocode -> routes -> checkpoints ->
  weather -> risk -> ranking): tested end-to-end with a stubbed routing
  response (since that's the one piece needing a key this repo doesn't
  ship with), confirmed correct checkpoint spacing, ETAs, and a full
  49-point hourly forecast series per checkpoint.
- Frontend builds clean (`npm run build`), loads in a browser, form
  submission round-trips through the real network stack to the real
  backend (confirmed via the browser's dev console, not just assumed).

## Not yet done (needs an OpenRouteService key + your own pass)

- Get a free ORS key and drop it in `backend/.env`, then run a real request
  end-to-end to see actual routes/map/heatmap render.
- Pick a real test route or two worth walking through in the Loom
  (something with genuine weather variety is more interesting than a
  clear-sky corridor -- check a mountain/winter route if you want visible
  risk coloring).
- Deploy both halves somewhere public for the "hosted version" link --
  Render (backend, free tier) + Vercel or Netlify (frontend) is a quick
  combo; set `VITE_API_BASE` on the frontend to the deployed backend URL
  and `CORS_ALLOWED_ORIGINS`/`DJANGO_ALLOWED_HOSTS` on the backend to match.
- Record the 5-10 min Loom walkthrough yourself (per the assessment's own
  rules, this is real coding + your own voice -- can't be done for you).
- Reply in the original email thread ("Full Stack Developer | Next Step |")
  with the GitHub repo link, hosted app link, and Loom link -- not a
  separate form, per Ena's instructions.
