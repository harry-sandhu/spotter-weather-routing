export default function RouteSummaryList({ routes, recommendedIndex, selectedIndex, onSelect }) {
  return (
    <div className="route-summary-list">
      {routes.map((route, idx) => (
        <button
          key={idx}
          className={`route-card ${idx === selectedIndex ? "selected" : ""}`}
          onClick={() => onSelect(idx)}
        >
          <div className="route-card-title">
            Route {idx + 1}
            {idx === recommendedIndex && <span className="recommended-badge">Recommended</span>}
          </div>
          <div className="route-card-stats">
            <span>{route.distance_miles} mi</span>
            <span>{Math.round(route.summary.duration_minutes)} min</span>
          </div>
          <div className="route-card-stats">
            <span>Severe: {route.summary.severe_miles} mi</span>
            <span>High: {route.summary.high_miles} mi</span>
          </div>
          {route.summary.no_travel && <div className="no-travel-warning">Contains a No Travel segment</div>}
        </button>
      ))}
    </div>
  );
}
