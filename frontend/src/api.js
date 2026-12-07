const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

export async function planRoute({ origin, destination, departureTime, loadLb }) {
  const resp = await fetch(`${API_BASE}/api/plan-route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      origin,
      destination,
      departure_time: departureTime,
      load_lb: loadLb,
    }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${resp.status})`);
  }
  return resp.json();
}
