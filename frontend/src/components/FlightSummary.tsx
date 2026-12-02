import type { Airport, Flight } from "../api/types";
import { formatDate, formatDuration, formatTime } from "../format";

interface Props {
  flight: Flight;
  airports: Map<number, Airport>;
}

function describe(airports: Map<number, Airport>, id: number): string {
  const airport = airports.get(id);
  return airport ? `${airport.city} (${airport.iata_code})` : `Airport #${id}`;
}

// A short description of one flight, shown above the seat map and on the order page.
export function FlightSummary({ flight, airports }: Props) {
  return (
    <div className="summary">
      <h2>
        {describe(airports, flight.origin_id)} → {describe(airports, flight.destination_id)}
      </h2>
      <p>
        Flight {flight.flight_number} · {formatDate(flight.departure_time)} ·{" "}
        {formatTime(flight.departure_time)}–{formatTime(flight.arrival_time)} UTC ·{" "}
        {formatDuration(flight.departure_time, flight.arrival_time)}
      </p>
    </div>
  );
}
