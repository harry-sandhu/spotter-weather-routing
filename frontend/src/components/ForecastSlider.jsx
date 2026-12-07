export default function ForecastSlider({ hourOffset, onChange, departureTime }) {
  const label = new Date(new Date(departureTime).getTime() + hourOffset * 3600 * 1000).toLocaleString(
    undefined,
    { weekday: "short", hour: "numeric", minute: "2-digit" }
  );

  return (
    <div className="forecast-slider">
      <label>
        Forecast hour: +{hourOffset}h ({label})
        <input
          type="range"
          min={0}
          max={48}
          step={1}
          value={hourOffset}
          onChange={(e) => onChange(Number(e.target.value))}
        />
      </label>
    </div>
  );
}
