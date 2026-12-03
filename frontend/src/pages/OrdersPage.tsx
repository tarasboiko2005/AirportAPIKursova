import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";

import { ApiError } from "../api/client";
import type { Airport, Flight, Order } from "../api/types";
import { useKey } from "../auth/KeyContext";
import { CancelOrderButton } from "../components/CancelOrderButton";
import { FlightSummary } from "../components/FlightSummary";
import { formatDate, formatPrice, formatTime } from "../format";
import { STATUS_TEXT } from "../orderStatus";

const PAGE_SIZE = 20;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

export function OrdersPage() {
  const { request } = useKey();
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [flights, setFlights] = useState<Map<number, Flight>>(new Map());
  const [airports, setAirports] = useState<Map<number, Airport>>(new Map());
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // The order list does not say which flight an order is for, only its tickets do. Flights
  // are fetched once per distinct id (one request each, fine for a page of 20 orders).
  const loadFlights = useCallback(
    async (batch: Order[], known: Map<number, Flight>) => {
      const missing = [...new Set(batch.flatMap((o) => o.tickets.map((t) => t.flight_id)))].filter(
        (id) => !known.has(id),
      );
      if (missing.length === 0) return;
      const loaded = await Promise.all(missing.map((id) => request<Flight>(`/flights/${id}`)));
      setFlights((current) => new Map([...current, ...loaded.map((f) => [f.id, f] as const)]));
    },
    [request],
  );

  const loadPage = useCallback(
    async (offset: number) => {
      const page = await request<Order[]>(`/orders?limit=${PAGE_SIZE}&offset=${offset}`);
      setOrders((current) => (offset === 0 ? page : [...(current ?? []), ...page]));
      setHasMore(page.length === PAGE_SIZE);
      return page;
    },
    [request],
  );

  useEffect(() => {
    Promise.all([loadPage(0), request<Airport[]>("/airports?limit=200")])
      .then(async ([page, loadedAirports]) => {
        setAirports(new Map(loadedAirports.map((a) => [a.id, a])));
        await loadFlights(page, new Map());
      })
      .catch((caught) => setError(errorText(caught)));
  }, [request, loadPage, loadFlights]);

  async function handleLoadMore() {
    setLoadingMore(true);
    try {
      const page = await loadPage(orders?.length ?? 0);
      await loadFlights(page, flights);
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setLoadingMore(false);
    }
  }

  function replaceOrder(updated: Order) {
    setOrders((current) => (current ?? []).map((o) => (o.id === updated.id ? updated : o)));
  }

  return (
    <section>
      <h1>My orders</h1>

      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {orders === null && error === null && <p>Loading orders…</p>}

      {orders !== null && orders.length === 0 && (
        <div className="empty">
          <div className="empty-icon" aria-hidden="true">
            🧳
          </div>
          <p className="empty-title">You have no orders yet</p>
          <Link to="/" className="button-link">
            Find a flight
          </Link>
        </div>
      )}

      {orders !== null && orders.length > 0 && (
        <ul className="orders">
          {orders.map((order) => {
            const flight = flights.get(order.tickets[0]?.flight_id ?? -1);
            return (
              <li key={order.id} className={`card order ${order.status}`}>
                <div className="order-head">
                  <strong>Order {order.id}</strong>
                  <span className={`status ${order.status}`}>{STATUS_TEXT[order.status]}</span>
                </div>

                {flight !== undefined && <FlightSummary flight={flight} airports={airports} />}

                {order.tickets.length > 0 && (
                  <ul className="seat-chips" aria-label="Seats">
                    {order.tickets.map((ticket) => (
                      <li key={ticket.id}>{ticket.seat}</li>
                    ))}
                  </ul>
                )}
                <p>
                  Total: <strong>{formatPrice(order.total_price)}</strong> · created{" "}
                  {formatDate(order.created_at)} {formatTime(order.created_at)} UTC
                </p>
                {order.status === "booked" && (
                  <p className="hint">Pay before {formatTime(order.expires_at)} UTC.</p>
                )}

                <div className="order-actions">
                  <Link to={`/orders/${order.id}`} className="button-link">
                    {order.status === "booked" ? "Open and pay" : "Open"}
                  </Link>
                  {order.status === "booked" && (
                    <CancelOrderButton orderId={order.id} onCancelled={replaceOrder} />
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {hasMore && (
        <button type="button" onClick={handleLoadMore} disabled={loadingMore}>
          {loadingMore ? "Loading…" : "Load more"}
        </button>
      )}
    </section>
  );
}
