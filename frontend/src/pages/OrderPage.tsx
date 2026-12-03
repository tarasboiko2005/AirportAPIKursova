import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import { ApiError } from "../api/client";
import type { Airport, CheckoutSession, Flight, Order } from "../api/types";
import { useKey } from "../auth/KeyContext";
import { CancelOrderButton } from "../components/CancelOrderButton";
import { FlightSummary } from "../components/FlightSummary";
import { formatCountdown, formatPrice } from "../format";
import { useCountdown } from "../hooks/useCountdown";
import { STATUS_TEXT } from "../orderStatus";
import { rememberPayingOrder } from "../pendingOrder";

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

export function OrderPage() {
  const { orderId } = useParams();
  const { request } = useKey();
  const [order, setOrder] = useState<Order | null>(null);
  const [flight, setFlight] = useState<Flight | null>(null);
  const [airports, setAirports] = useState<Map<number, Airport>>(new Map());
  const [error, setError] = useState<string | null>(null);
  const [paying, setPaying] = useState(false);

  const loadOrder = useCallback(async () => {
    try {
      setOrder(await request<Order>(`/orders/${orderId}`));
    } catch (caught) {
      setError(errorText(caught));
    }
  }, [request, orderId]);

  useEffect(() => {
    void loadOrder();
  }, [loadOrder]);

  // The route is shown only while the order still holds seats (they tell which flight it is).
  const flightId = order?.tickets[0]?.flight_id;
  useEffect(() => {
    if (flightId === undefined) return;
    Promise.all([request<Flight>(`/flights/${flightId}`), request<Airport[]>("/airports?limit=200")])
      .then(([loadedFlight, loadedAirports]) => {
        setFlight(loadedFlight);
        setAirports(new Map(loadedAirports.map((a) => [a.id, a])));
      })
      .catch((caught) => setError(errorText(caught)));
  }, [request, flightId]);

  const secondsLeft = useCountdown(order?.status === "booked" ? order.expires_at : null);

  // When the timer reaches zero the server decides: asking for the order again lets it close
  // the order (status "expired") and release the seats.
  useEffect(() => {
    if (secondsLeft === 0) void loadOrder();
  }, [secondsLeft, loadOrder]);

  async function handlePay() {
    setPaying(true);
    setError(null);
    try {
      const checkout = await request<CheckoutSession>("/payments/checkout-session", {
        method: "POST",
        body: JSON.stringify({ order_id: Number(orderId) }),
      });
      rememberPayingOrder(checkout.order_id);
      // Leave our site: the card is entered on Stripe's own page, never on ours.
      window.location.assign(checkout.checkout_url);
    } catch (caught) {
      setError(errorText(caught));
      setPaying(false);
    }
  }

  return (
    <section>
      <p>
        <Link to="/">← Back to flights</Link>
      </p>
      <h1>Order {orderId}</h1>

      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {order !== null && (
        <>
          {flight !== null && <FlightSummary flight={flight} airports={airports} />}

          <div className="card order-card">
            <p className="order-status">
              <span>Status</span>
              <strong className={`status ${order.status}`}>{STATUS_TEXT[order.status]}</strong>
            </p>
            {order.tickets.length > 0 && (
              <ul className="seat-chips" aria-label="Seats">
                {order.tickets.map((ticket) => (
                  <li key={ticket.id}>{ticket.seat}</li>
                ))}
              </ul>
            )}
            <p className="total-row">
              <span>Total</span>
              <strong>{formatPrice(order.total_price)}</strong>
            </p>

            {order.status === "booked" && secondsLeft !== null && (
              // In the last two minutes the timer turns red and pulses to push the customer to pay.
              <p className={secondsLeft <= 120 ? "timer urgent" : "timer"} role="timer">
                <span className="timer-label">Time left to pay</span>
                <strong className="timer-digits">{formatCountdown(secondsLeft)}</strong>
              </p>
            )}
            {order.status === "booked" && secondsLeft !== 0 && (
              <>
                <div className="order-actions">
                  <button type="button" className="pay" onClick={handlePay} disabled={paying}>
                    {paying ? "Opening Stripe…" : "Pay now"}
                  </button>
                  <CancelOrderButton orderId={order.id} onCancelled={setOrder} />
                </div>
                <p className="hint">Test mode: use the card 4242 4242 4242 4242, any future date and CVC.</p>
              </>
            )}
            {order.status === "cancelled" && (
              <p className="hint">This order was cancelled and its seats were released.</p>
            )}
            {order.status === "paid" && <p className="hint">Thank you! Your seats are confirmed.</p>}
            {order.status === "expired" && (
              <p className="hint">The 15 minutes are over, the seats were released. Book again.</p>
            )}
          </div>
        </>
      )}
    </section>
  );
}
