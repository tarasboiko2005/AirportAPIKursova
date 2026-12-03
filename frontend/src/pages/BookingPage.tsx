import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { ApiError } from "../api/client";
import type { Airport, Flight, Order, Ticket } from "../api/types";
import { useKey } from "../auth/KeyContext";
import { AirportWeather } from "../components/AirportWeather";
import { FlightSummary } from "../components/FlightSummary";
import { SeatMap } from "../components/SeatMap";
import { formatCents, priceToCents } from "../format";

// The backend accepts at most 20 tickets in one order.
const MAX_SEATS = 20;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

export function BookingPage() {
  const { flightId } = useParams();
  const { request } = useKey();
  const navigate = useNavigate();

  const [flight, setFlight] = useState<Flight | null>(null);
  const [airports, setAirports] = useState<Map<number, Airport>>(new Map());
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [booking, setBooking] = useState(false);

  const loadTickets = useCallback(async () => {
    const list = await request<Ticket[]>(`/flights/${flightId}/tickets?limit=200`);
    setTickets(list);
    // A seat that someone else took meanwhile must not stay selected.
    const free = new Set(list.filter((t) => t.status === "available").map((t) => t.id));
    setSelected((current) => new Set([...current].filter((id) => free.has(id))));
  }, [request, flightId]);

  useEffect(() => {
    if (!/^\d+$/.test(flightId ?? "")) {
      setError("Invalid flight address.");
      return;
    }
    Promise.all([
      request<Flight>(`/flights/${flightId}`),
      request<Airport[]>("/airports?limit=200"),
      loadTickets(),
    ])
      .then(([loadedFlight, loadedAirports]) => {
        setFlight(loadedFlight);
        setAirports(new Map(loadedAirports.map((a) => [a.id, a])));
      })
      .catch((caught) => setError(errorText(caught)));
  }, [request, flightId, loadTickets]);

  function toggle(ticket: Ticket) {
    setError(null);
    if (!selected.has(ticket.id) && selected.size >= MAX_SEATS) {
      setError(`You can book at most ${MAX_SEATS} seats at once.`);
      return;
    }
    const next = new Set(selected);
    if (next.has(ticket.id)) {
      next.delete(ticket.id);
    } else {
      next.add(ticket.id);
    }
    setSelected(next);
  }

  const chosen = useMemo(
    () => (tickets ?? []).filter((ticket) => selected.has(ticket.id)),
    [tickets, selected],
  );
  const totalCents = chosen.reduce((sum, ticket) => sum + priceToCents(ticket.price), 0);

  async function handleBook() {
    setBooking(true);
    setError(null);
    try {
      const order = await request<Order>("/orders", {
        method: "POST",
        body: JSON.stringify({ ticket_ids: chosen.map((ticket) => ticket.id) }),
      });
      navigate(`/orders/${order.id}`);
    } catch (caught) {
      setError(errorText(caught));
      if (caught instanceof ApiError && caught.status === 409) {
        // Somebody was faster: show the current seat map so the user can pick again.
        await loadTickets().catch(() => undefined);
      }
    } finally {
      setBooking(false);
    }
  }

  return (
    <section>
      <p>
        <Link to="/">← Back to flights</Link>
      </p>
      <h1>Choose your seats</h1>

      {flight !== null && <FlightSummary flight={flight} airports={airports} />}

      {flight !== null && airports.has(flight.origin_id) && airports.has(flight.destination_id) && (
        <div className="weather-row">
          <AirportWeather airport={airports.get(flight.origin_id)!} />
          <AirportWeather airport={airports.get(flight.destination_id)!} />
        </div>
      )}

      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {tickets === null && error === null && <p>Loading seats…</p>}

      {tickets !== null && (
        <div className="booking">
          <div>
            <SeatMap tickets={tickets} selected={selected} onToggle={toggle} />
            <p className="legend">
              <span className="legend-item">
                <span className="swatch free" /> Available
              </span>
              <span className="legend-item">
                <span className="swatch chosen" /> Selected
              </span>
              <span className="legend-item">
                <span className="swatch taken" /> Taken
              </span>
            </p>
          </div>

          <aside className="card basket">
            <h2>Your seats</h2>
            {chosen.length === 0 ? (
              <p className="hint">Click seats on the plane to select them.</p>
            ) : (
              <>
                <ul className="seat-chips">
                  {chosen.map((ticket) => (
                    <li key={ticket.id}>{ticket.seat}</li>
                  ))}
                </ul>
                <p className="basket-total">
                  <span>Total</span>
                  <strong>{formatCents(totalCents)}</strong>
                </p>
              </>
            )}
            <button type="button" disabled={chosen.length === 0 || booking} onClick={handleBook}>
              {booking ? "Booking…" : "Book seats"}
            </button>
            <p className="hint">The seats are held for 15 minutes, then you need to pay.</p>
          </aside>
        </div>
      )}
    </section>
  );
}
