# Handoff: Spotter "Weather-Aware Truck Routing" take-home

You're picking this up from an earlier agent that built the initial
scaffold. The candidate is Harcharan Singh, applying for a Remote Full
Stack Engineer role at Spotter Labs. Read this whole file before touching
code -- it tells you what's real, what's a placeholder, and what judgment
calls were already made so you don't redo or contradict them without reason.

## The actual assignment

Original spec PDF (`fs-assessment-spotter.pdf`) was read and transcribed by
the earlier agent -- full text isn't re-attached here, but the critical
facts are:

- **Scoring weights**: 40% routing/weather/risk logic, 40% UI/map/heatmap
  smoothness and performance, 15% code quality, 5% documentation and
  walkthrough. In that order of importance. Do not spend disproportionate
  effort polishing docs or micro-refactoring at the expense of the 80%
  that's logic + UI.
- Explicit instruction in the PDF: **"Prioritize correctness and clarity
  over extra features."** Do not add scope (auth, persistence, multi-leg
  trips, saved history, etc.) that isn't asked for. This is a 4-day,
  16-work-hour-max assessment -- working, correct, and clean beats
  ambitious and half-finished.
- Deliverables required: GitHub repo link, hosted app link, 5-10 min Loom
  walkthrough, all three posted as a reply in the original email thread
  ("Full Stack Developer | Next Step |" from Ena at Spotter) -- not a
  separate form.
- ~4% of candidates who complete this advance to interview. $100 bonus if
  selected to advance. Treat this as genuinely competitive, not a formality.

## What "extraordinary" means here, concretely

Don't aim for "looks like a tutorial CRUD app with a map bolted on." Aim
for: a reviewer opens this, plays with 2-3 different routes (including at
least one with real adverse weather so the risk coloring actually shows
something), and comes away thinking "this person understood the domain,
not just the UI library." Concretely:

- The risk/routing logic should be visibly correct against the PDF's exact
  thresholds, not approximately right. (It already is -- see Verified
  below -- don't weaken it while refactoring.)
  It should correctly handle the load-weight overrides, which are easy to
  get subtly wrong (e.g. applying them to the *combined* risk instead of
  specifically to the wind-derived risk before combining with rain/snow --
  the current implementation does the latter, which is the correct reading
  of the PDF; verify you understand why before changing it).
- The map/heatmap should feel alive and responsive, not like a static
  screenshot with a slider bolted on. Smooth slider scrubbing, sensible
  default zoom/bounds that actually frame the route, markers that don't
  flicker/jump on re-render.
- No unhandled error states left bare in the UI (geocoding failure, ORS
  key missing, ORS rate limit, Open-Meteo timeout, a destination with no
  drivable HGV route). Each should surface a clear, specific message to
  the user, not a raw stack trace or a silent blank screen.
- Code quality: this is a judged category on its own (15%), separate from
  "does it work." Keep the separation of concerns that's already there
  (risk.py / checkpoints.py / weather_client.py / routing_client.py /
  geocode.py are each single-purpose and independently testable) -- don't
  collapse it into one big view function to save time.
- Do NOT pad this with features nobody asked for (user accounts, saved
  trips, PDF export, dark mode, etc.) just to look impressive. That
  directly contradicts the PDF's own "prioritize correctness and clarity
  over extra features" instruction, and padding is exactly what separates
  a mediocre take-home from a good one in the reviewer's eyes -- it reads
  as not having listened to the brief.

## What's already done and verified (don't redo blindly -- read it first)

Full repo at this folder. Key files:

- `backend/routing_app/risk.py` -- thresholds + load overrides + route
  ranking. **Unit-tested inline already** (wind/rain/snow boundaries, both
  load overrides, the 4-tier rank_routes tiebreak chain including the
  "any No Travel checkpoint sinks the route" rule). Tests passed. If you
  change this file, re-verify against the PDF table, don't just trust that
  it compiles.
- `backend/routing_app/checkpoints.py` -- polyline walking, mile-marker
  interpolation, ETA calculation (constant-average-speed assumption across
  the whole route -- documented limitation, see below), 49-point hourly
  forecast series per checkpoint.
- `backend/routing_app/geocode.py` (Nominatim) and `weather_client.py`
  (Open-Meteo) -- both **tested live against the real APIs**, both free,
  no key needed, both confirmed working as of 2026-12-07.
- `backend/routing_app/routing_client.py` (OpenRouteService, driving-hgv
  profile, alternative_routes) -- **not yet tested against the real API**
  because it needs a paid-tier-free-but-signup-required API key that
  wasn't obtained in this session. The integration code compiles and the
  rest of the pipeline was verified end-to-end with this one function
  mocked out (stubbed with a straight-line fake route) -- geocode -> real
  routing_client -> checkpoints -> real weather -> risk -> ranking all
  confirmed correct with real external data except routing itself.
- Frontend: builds clean (`npm run build`), confirmed rendering correctly
  in an actual browser (Playwright), confirmed the full network round trip
  to the backend works (fixed a real CORS bug in this session: the default
  `CORS_ALLOWED_ORIGINS` only listed port 5173, and a port collision during
  testing put the dev server on 5174 and got blocked -- now allows both).
  Confirmed error states render as readable text in the sidebar rather than
  silently failing.

## What's NOT done -- this is the actual remaining work

1. **Get an OpenRouteService API key** (free, https://openrouteservice.org/dev/#/signup,
   roughly a minute) and put it in `backend/.env`. Until this exists, the
   app cannot produce a real route -- this blocks everything else.
2. **Run real end-to-end tests** once the key exists: multiple origin/
   destination pairs, at least one with genuinely bad weather on the route
   (check a mountain pass or a route currently under a storm system) so the
   Severe/No-Travel coloring and the "no_travel sinks the route" ranking
   rule are visibly exercised, not just theoretically correct.
3. **Re-examine two judgment calls the earlier agent made** where the PDF
   was ambiguous, and tighten them if you find a better reading or if
   testing reveals they produce bad UX:
   - Checkpoint sampling interval (10/25/50 mi) is currently chosen by
     total route distance (`checkpoints.sample_interval_miles`): <=75mi -> 10mi,
     <=300mi -> 25mi, else 50mi. The PDF just lists three numbers without
     saying when each applies -- this was the earlier agent's own
     interpretation. If testing shows it produces too few or too many
     checkpoints to look good on the map/heatmap, adjust the breakpoints,
     but keep a documented reason, don't just pick arbitrary numbers.
   - ETA per checkpoint assumes constant average speed across the whole
     route (`total_duration * mile/total_distance`). ORS returns richer
     per-step duration data that could make this more accurate if there's
     time budget left after the above is solid -- but this is a "nice to
     have," not required; don't spend the limited hour budget here before
     the routing key / real-route testing / UI polish are done.
4. **UI/map polish pass** (40% of the grade -- don't shortchange this):
   test the heatmap and slider against a real multi-route response and
   smooth out anything janky (re-render flicker, zoom/bounds not framing
   the route, popup content overflow, mobile/narrow-viewport layout --
   current CSS is desktop-oriented, a brief check on a narrow viewport is
   worth doing).
5. **Deploy both halves** for the "hosted version" requirement. Render
   (backend) + Vercel/Netlify (frontend) is the quick free combo. Update
   `VITE_API_BASE`, `CORS_ALLOWED_ORIGINS`, `DJANGO_ALLOWED_HOSTS`
   accordingly.
6. **Do not** record the Loom walkthrough or send/reply to the email
   thread yourself -- those are explicitly Harry's own voice/own account
   per the assessment's own rules and prior instructions in this project.
   Leave those as his final manual steps once the app actually works.
7. **Do not** commit `backend/.env` or `frontend/.env` (both gitignored
   already) -- they'll contain the real ORS key once added.

## Constraints to respect

- 4-day window, max 16 work hours total for the whole assessment (per the
  PDF) -- budget remaining effort accordingly; this isn't a green light to
  rebuild from scratch or gold-plate.
- Today's effective deadline is tight (session this was scaffolded in
  flagged it as due ~Dec 8, 2026) -- prioritize "key obtained, real routes
  render correctly, UI doesn't look broken" over any deeper refactor.

## Deliverables status (as of 2026-12-08)

- GitHub repo: https://github.com/harry-sandhu/spotter-weather-routing
  (public, MIT licensed)
- Live app: https://spotter-weather-routing-puce.vercel.app
- Backend: https://spotter-weather-routing-backend.onrender.com
- Walkthrough video: https://youtu.be/0lPN8KC43hg
- Remaining step: reply to the original email thread with these links --
  Harry's own voice/account, per the constraint above.
