import { useEffect, useRef, useState } from "react";

import { planRoute } from "./api";
import ForecastSlider from "./components/ForecastSlider";
import MapView from "./components/MapView";
import RouteForm from "./components/RouteForm";
import RouteSummaryList from "./components/RouteSummaryList";

export default function App() {
  const [plan, setPlan] = useState(null);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [hourOffset, setHourOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const abortRef = useRef(null);

  // Cancel any in-flight request on unmount, so a response that arrives
  // after navigating away doesn't call setState on an unmounted component.
  useEffect(() => () => abortRef.current?.abort(), []);

  async function handleSubmit(formValues) {
    // The submit button is disabled while loading, but abort any stray
    // in-flight request anyway before starting a new one -- cheap
    // insurance against a stale response overwriting a fresher one.
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    try {
      const result = await planRoute(formValues, controller.signal);
      setPlan(result);
      setSelectedIndex(result.recommended_route_index);
      setHourOffset(0);
    } catch (err) {
      if (err.name !== "AbortError") {
        setError(err.message);
      }
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  }

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <RouteForm onSubmit={handleSubmit} loading={loading} />
        {error && <p className="error">{error}</p>}
        {plan && (
          <>
            <RouteSummaryList
              routes={plan.routes}
              recommendedIndex={plan.recommended_route_index}
              selectedIndex={selectedIndex}
              onSelect={setSelectedIndex}
            />
            <ForecastSlider hourOffset={hourOffset} onChange={setHourOffset} departureTime={plan.departure_time} />
          </>
        )}
      </aside>
      <main className="map-pane">
        {plan ? (
          <MapView
            routes={plan.routes}
            selectedIndex={selectedIndex}
            recommendedIndex={plan.recommended_route_index}
            hourOffset={hourOffset}
            origin={plan.origin}
          />
        ) : (
          <div className="map-placeholder">Plan a route to see it on the map.</div>
        )}
      </main>
    </div>
  );
}
