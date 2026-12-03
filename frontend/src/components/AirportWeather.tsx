import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../api/client";
import type { Airport, Weather } from "../api/types";
import { useKey } from "../auth/KeyContext";
import { formatTime } from "../format";
import { weatherIcon } from "../weatherIcon";

// Current weather at one airport. Each card loads on its own, so if the weather service is
// down (the backend answers 503) only the cards show a message and the rest of the page works.
export function AirportWeather({ airport }: { airport: Airport }) {
  const { request } = useKey();
  const [weather, setWeather] = useState<Weather | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setWeather(await request<Weather>(`/airports/${airport.iata_code}/weather`));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }, [request, airport.iata_code]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="card weather">
      <h3>
        Weather in {airport.city} ({airport.iata_code})
      </h3>

      {loading && weather === null && (
        <>
          <span className="skeleton skeleton-wide" aria-hidden="true" />
          <span className="visually-hidden" role="status">
            Loading weather…
          </span>
        </>
      )}

      {weather !== null && (
        <>
          <div className="weather-main">
            <span className="weather-icon" aria-hidden="true">
              {weatherIcon(weather.weather_code)}
            </span>
            <div>
              <p className="temperature">{Math.round(weather.temperature_c)} °C</p>
              <p>{weather.description}</p>
            </div>
          </div>
          <p className="hint">
            Wind {Math.round(weather.wind_speed_kmh)} km/h · as of {formatTime(weather.observed_at)}{" "}
            UTC
          </p>
        </>
      )}

      {error !== null && (
        <>
          <p className="error" role="alert">
            {error}
          </p>
          <button type="button" onClick={load} disabled={loading}>
            {loading ? "Retrying…" : "Try again"}
          </button>
        </>
      )}
    </div>
  );
}
