import { useState } from "react";

export default function RouteForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Denver, CO");
  const [departureTime, setDepartureTime] = useState(() => {
    const d = new Date(Date.now() + 60 * 60 * 1000);
    return d.toISOString().slice(0, 16);
  });
  const [loadLb, setLoadLb] = useState(35000);

  function handleSubmit(e) {
    e.preventDefault();
    onSubmit({
      origin,
      destination,
      departureTime: new Date(departureTime).toISOString(),
      loadLb: Number(loadLb),
    });
  }

  return (
    <form className="route-form" onSubmit={handleSubmit}>
      <label>
        Origin
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} required />
      </label>
      <label>
        Destination
        <input value={destination} onChange={(e) => setDestination(e.target.value)} required />
      </label>
      <label>
        Departure date/time
        <input
          type="datetime-local"
          value={departureTime}
          onChange={(e) => setDepartureTime(e.target.value)}
          required
        />
      </label>
      <label>
        Load weight (lb)
        <input
          type="number"
          min="0"
          value={loadLb}
          onChange={(e) => setLoadLb(e.target.value)}
          required
        />
      </label>
      <button type="submit" disabled={loading}>
        {loading ? "Planning..." : "Plan route"}
      </button>
    </form>
  );
}
