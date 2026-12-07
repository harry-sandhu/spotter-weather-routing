import L from "leaflet";
import "leaflet.heat";
import { useEffect, useMemo, useRef } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, Tooltip, TileLayer, useMap } from "react-leaflet";

import { RISK_COLORS, RISK_SCORE } from "../riskColors";

// Checkpoint markers encode risk by color, which colorblind users and
// screen readers can't read. Pairing it with a size step and a permanent
// text tooltip (not just the click-to-open popup) gives everyone a
// non-color way to tell the levels apart at a glance.
const MARKER_RADIUS = { Low: 5, Moderate: 6, High: 7, Severe: 8, "No Travel": 10 };

function HeatmapLayer({ points }) {
  const map = useMap();
  // Dragging the forecast slider changes `points` on every tick. Tearing
  // down and recreating the whole heat layer each time is the expensive
  // part of that (it rebuilds the canvas from scratch); setLatLngs on a
  // layer that's already on the map just redraws with the new data, which
  // is what leaflet.heat is built for.
  const heatRef = useRef(null);

  useEffect(() => {
    return () => {
      if (heatRef.current) {
        map.removeLayer(heatRef.current);
        heatRef.current = null;
      }
    };
  }, [map]);

  useEffect(() => {
    if (!points.length) {
      if (heatRef.current) {
        map.removeLayer(heatRef.current);
        heatRef.current = null;
      }
      return;
    }
    if (heatRef.current) {
      heatRef.current.setLatLngs(points);
    } else {
      heatRef.current = L.heatLayer(points, { radius: 30, blur: 22, maxZoom: 9 }).addTo(map);
    }
  }, [map, points]);

  return null;
}

function RiskLegend() {
  return (
    <div className="risk-legend" aria-label="Risk level legend">
      {Object.keys(RISK_COLORS).map((level) => (
        <div className="risk-legend-item" key={level}>
          <span className="risk-legend-swatch" style={{ backgroundColor: RISK_COLORS[level] }} />
          {level}
        </div>
      ))}
    </div>
  );
}

function FitBoundsToRoutes({ routes }) {
  const map = useMap();
  useEffect(() => {
    const allPoints = routes.flatMap((route) => route.geometry);
    if (allPoints.length < 2) return;
    map.fitBounds(L.latLngBounds(allPoints), { padding: [32, 32] });
  }, [map, routes]);
  return null;
}

export default function MapView({ routes, selectedIndex, recommendedIndex, hourOffset, origin }) {
  // Heatmap covers the corridor of ALL candidate routes, not just the
  // selected one, so the driver can see what the alternatives looked like
  // weather-wise before committing to the recommendation.
  const heatPoints = useMemo(() => {
    const points = [];
    for (const route of routes) {
      for (const cp of route.checkpoints) {
        const hour = cp.forecast_series[hourOffset] ?? cp.forecast_series[cp.forecast_series.length - 1];
        points.push([cp.lat, cp.lon, RISK_SCORE[hour.risk] / 5]);
      }
    }
    return points;
  }, [routes, hourOffset]);

  const center = origin ? [origin.lat, origin.lon] : [39.8, -98.6];

  return (
    <>
      <RiskLegend />
      <MapContainer center={center} zoom={6} className="map-view">
      <TileLayer
        attribution='&copy; OpenStreetMap contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <HeatmapLayer points={heatPoints} />
      <FitBoundsToRoutes routes={routes} />
      {routes.map((route, idx) => (
        <Polyline
          key={idx}
          positions={route.geometry}
          pathOptions={{
            color: idx === selectedIndex ? "#1565c0" : "#9e9e9e",
            weight: idx === selectedIndex ? 5 : 3,
            opacity: idx === selectedIndex ? 0.9 : 0.5,
          }}
        />
      ))}
      {routes[selectedIndex]?.checkpoints.map((cp, i) => {
        const hour = cp.forecast_series[hourOffset] ?? cp.forecast_series[cp.forecast_series.length - 1];
        return (
          <CircleMarker
            key={i}
            center={[cp.lat, cp.lon]}
            radius={MARKER_RADIUS[hour.risk] ?? 7}
            pathOptions={{ color: RISK_COLORS[hour.risk], fillOpacity: 0.9 }}
          >
            <Tooltip direction="top" offset={[0, -4]}>
              {hour.risk}
            </Tooltip>
            <Popup>
              <strong>Mile {cp.mile}</strong>
              <br />
              Risk at +{hourOffset}h: {hour.risk}
              <br />
              Wind {hour.wind_mph.toFixed(1)} mph · Rain {hour.rain_inhr.toFixed(2)} in/hr · Snow{" "}
              {hour.snow_inhr.toFixed(2)} in/hr
              <br />
              ETA (actual route timing): {new Date(cp.eta).toLocaleString()}
            </Popup>
          </CircleMarker>
        );
      })}
      {routes.length > 0 && selectedIndex === recommendedIndex && (
        <CircleMarker
          center={[routes[selectedIndex].checkpoints[0].lat, routes[selectedIndex].checkpoints[0].lon]}
          radius={9}
          pathOptions={{ color: "#1565c0", fillOpacity: 1 }}
        />
      )}
      </MapContainer>
    </>
  );
}
