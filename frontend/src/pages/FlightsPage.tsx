import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import type { Airport, Flight } from "../api/types";
import { FlightList, FlightSkeletons } from "../components/FlightList";
import { useKey } from "../auth/KeyContext";

interface Filters {
  origin: string; // IATA code, "" means any
  destination: string;
  date: string; // YYYY-MM-DD, "" means any
}

const NO_FILTERS: Filters = { origin: "", destination: "", date: "" };

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

export function FlightsPage() {
  const { request } = useKey();
  const [airports, setAirports] = useState<Airport[]>([]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [flights, setFlights] = useState<Flight[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Every search gets a number; only the newest one may update the screen, so a slow old
  // answer can never overwrite a newer one.
  const latestSearch = useRef(0);

  const airportsById = useMemo(() => new Map(airports.map((a) => [a.id, a])), [airports]);

  const search = useCallback(
    async (wanted: Filters) => {
      const searchId = ++latestSearch.current;
      setLoading(true);
      setError(null);

      const params = new URLSearchParams({ limit: "200" });
      if (wanted.origin) params.set("origin", wanted.origin);
      if (wanted.destination) params.set("destination", wanted.destination);
      if (wanted.date) params.set("date", wanted.date);

      try {
        const found = await request<Flight[]>(`/flights?${params}`);
        if (searchId === latestSearch.current) setFlights(found);
      } catch (caught) {
        if (searchId === latestSearch.current) setError(errorText(caught));
      } finally {
        if (searchId === latestSearch.current) setLoading(false);
      }
    },
    [request],
  );

  // On opening the page: load the airports for the dropdowns and show all upcoming flights.
  useEffect(() => {
    request<Airport[]>("/airports?limit=200")
      .then(setAirports)
      .catch((caught) => setError(errorText(caught)));
    void search(NO_FILTERS);
  }, [request, search]);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (filters.origin !== "" && filters.origin === filters.destination) {
      setError("Origin and destination must be different airports.");
      return;
    }
    void search(filters);
  }

  function update(field: keyof Filters, value: string) {
    setFilters((current) => ({ ...current, [field]: value }));
  }

  return (
    <section>
      <h1>Find a flight</h1>

      <form className="search" onSubmit={handleSubmit}>
        <label>
          From
          <select value={filters.origin} onChange={(e) => update("origin", e.target.value)}>
            <option value="">Anywhere</option>
            {airports.map((airport) => (
              <option key={airport.id} value={airport.iata_code}>
                {airport.city} ({airport.iata_code})
              </option>
            ))}
          </select>
        </label>

        <label>
          To
          <select value={filters.destination} onChange={(e) => update("destination", e.target.value)}>
            <option value="">Anywhere</option>
            {airports.map((airport) => (
              <option key={airport.id} value={airport.iata_code}>
                {airport.city} ({airport.iata_code})
              </option>
            ))}
          </select>
        </label>

        <label>
          Date (UTC)
          <input type="date" value={filters.date} onChange={(e) => update("date", e.target.value)} />
        </label>

        <button type="submit" disabled={loading}>
          {loading ? "Searching…" : "Search"}
        </button>
      </form>

      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {flights === null && error === null && <FlightSkeletons />}
      {flights !== null && <FlightList flights={flights} airports={airportsById} busy={loading} />}
      <p className="note">All times are in UTC.</p>
    </section>
  );
}
