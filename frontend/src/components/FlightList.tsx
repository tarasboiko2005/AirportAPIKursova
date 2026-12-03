import type { CSSProperties } from "react";
import { Link } from "react-router";

import type { Airport, Flight } from "../api/types";
import { formatDate, formatDuration, formatPrice, formatTime } from "../format";

interface Props {
  flights: Flight[];
  airports: Map<number, Airport>;
  busy?: boolean; // a new search is running: the old list stays visible but dimmed
}

function place(airports: Map<number, Airport>, id: number) {
  const airport = airports.get(id);
  return airport ? { code: airport.iata_code, city: airport.city } : { code: `#${id}`, city: "" };
}

// Grey placeholder tickets shown while the first search is running.
export function FlightSkeletons() {
  return (
    <ul className="flights" aria-busy="true">
      <li className="visually-hidden" role="status">
        Loading flights…
      </li>
      {[0, 1, 2].map((index) => (
        <li key={index} className="flight" aria-hidden="true">
          <div className="flight-card">
            <div className="flight-main">
              <span className="skeleton skeleton-short" />
              <span className="skeleton skeleton-wide" />
            </div>
            <div className="flight-stub">
              <span className="skeleton skeleton-short" />
              <span className="skeleton skeleton-button" />
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function FlightList({ flights, airports, busy = false }: Props) {
  if (flights.length === 0) {
    return (
      <div className="empty">
        <svg className="empty-art" viewBox="0 0 160 100" aria-hidden="true">
          <circle className="art-sun" cx="122" cy="28" r="15" />
          <path
            className="art-cloud"
            d="M38 82h68a19 19 0 0 0 2-37.9A25 25 0 0 0 60 40a21 21 0 0 0-22 42z"
          />
          <path className="art-plane" d="M10 34 66 12 50 54z" />
          <path className="art-fold" d="M50 54 38 40 66 12z" />
        </svg>
        <p className="empty-title">No flights found</p>
        <p>Try other airports or another date.</p>
      </div>
    );
  }

  return (
    <ul className={busy ? "flights busy" : "flights"} aria-busy={busy}>
      {flights.map((flight, index) => {
        const origin = place(airports, flight.origin_id);
        const destination = place(airports, flight.destination_id);
        return (
          // --i staggers the entrance animation: each ticket starts a little after the previous.
          <li
            key={flight.id}
            className="flight"
            style={{ "--i": Math.min(index, 8) } as CSSProperties}
          >
            <div className="flight-card">
              <div className="flight-main">
                <div className="flight-meta">
                  <strong className="flight-number">{flight.flight_number}</strong>
                  <span>{formatDate(flight.departure_time)}</span>
                </div>
                <div className="flight-route">
                  <div className="endpoint">
                    <span className="time">{formatTime(flight.departure_time)}</span>
                    <span className="code">{origin.code}</span>
                    <span className="city">{origin.city}</span>
                  </div>
                  <div className="flight-path">
                    <span className="path-line" aria-hidden="true">
                      <span className="path-plane">✈</span>
                    </span>
                    <span className="duration">
                      {formatDuration(flight.departure_time, flight.arrival_time)}
                    </span>
                  </div>
                  <div className="endpoint endpoint-end">
                    <span className="time">{formatTime(flight.arrival_time)}</span>
                    <span className="code">{destination.code}</span>
                    <span className="city">{destination.city}</span>
                  </div>
                </div>
              </div>
              <div className="flight-stub">
                <div className="flight-price">
                  <span className="price">{formatPrice(flight.price)}</span>
                  <span className="per-seat">per seat</span>
                </div>
                <Link to={`/flights/${flight.id}`} className="button-link">
                  Select seats
                </Link>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
