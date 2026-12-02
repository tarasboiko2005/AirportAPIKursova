import { Link } from "react-router";

import type { Airport, Flight } from "../api/types";
import { formatDate, formatDuration, formatPrice, formatTime } from "../format";

interface Props {
  flights: Flight[];
  airports: Map<number, Airport>;
}

function place(airports: Map<number, Airport>, id: number) {
  const airport = airports.get(id);
  return airport ? { code: airport.iata_code, city: airport.city } : { code: `#${id}`, city: "" };
}

export function FlightList({ flights, airports }: Props) {
  if (flights.length === 0) {
    return <p className="empty">No flights found. Try other airports or another date.</p>;
  }

  return (
    <ul className="flights">
      {flights.map((flight) => {
        const origin = place(airports, flight.origin_id);
        const destination = place(airports, flight.destination_id);
        return (
          <li key={flight.id} className="flight">
            <div className="flight-meta">
              <strong>{flight.flight_number}</strong>
              <span>{formatDate(flight.departure_time)}</span>
            </div>
            <div className="flight-route">
              <div>
                <span className="time">{formatTime(flight.departure_time)}</span>{" "}
                <span className="code">{origin.code}</span>
                <div className="city">{origin.city}</div>
              </div>
              <div className="duration">
                {formatDuration(flight.departure_time, flight.arrival_time)}
              </div>
              <div>
                <span className="time">{formatTime(flight.arrival_time)}</span>{" "}
                <span className="code">{destination.code}</span>
                <div className="city">{destination.city}</div>
              </div>
            </div>
            <div className="flight-price">
              <span className="price">{formatPrice(flight.price)}</span>
              <span className="per-seat">per seat</span>
              <Link to={`/flights/${flight.id}`} className="button-link">
                Select seats
              </Link>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
