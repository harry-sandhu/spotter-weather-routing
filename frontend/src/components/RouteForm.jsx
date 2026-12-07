import { useState } from "react";

// datetime-local inputs display and parse in the browser's LOCAL time with
// no timezone info at all -- toISOString() is always UTC, so using it to
// build the input's value silently shifts the displayed (and, if never
// edited, submitted) time by the local UTC offset. This formats a Date
// using its local getters instead, matching what the input actually expects.
function toLocalDatetimeInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

export default function RouteForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Denver, CO");
  const [departureTime, setDepartureTime] = useState(() =>
    toLocalDatetimeInputValue(new Date(Date.now() + 60 * 60 * 1000))
  );
  const [loadLb, setLoadLb] = useState(35000);
  const minDepartureTime = toLocalDatetimeInputValue(new Date());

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
          min={minDepartureTime}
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
