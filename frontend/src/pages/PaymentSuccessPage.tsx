import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { ApiError } from "../api/client";
import type { VerifyResult } from "../api/types";
import { useKey } from "../auth/KeyContext";
import { formatPrice } from "../format";

// Stripe sends the customer here after the card page. We do not trust the address itself
// ("success" in the URL proves nothing): the backend asks Stripe whether the session is paid.
export function PaymentSuccessPage() {
  const [params] = useSearchParams();
  const sessionId = params.get("session_id");
  const { request } = useKey();
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const verify = useCallback(async () => {
    setChecking(true);
    setError(null);
    try {
      setResult(
        await request<VerifyResult>("/payments/verify", {
          method: "POST",
          body: JSON.stringify({ session_id: sessionId }),
        }),
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setChecking(false);
    }
  }, [request, sessionId]);

  // React runs effects twice in development; the ref keeps this to one request.
  const started = useRef(false);
  useEffect(() => {
    if (sessionId === null || started.current) return;
    started.current = true;
    void verify();
  }, [sessionId, verify]);

  if (sessionId === null) {
    return (
      <section className="result-section">
        <h1>Payment</h1>
        <p className="error">This page needs a payment session. Open it from the order page.</p>
        <Link to="/">← Back to flights</Link>
      </section>
    );
  }

  return (
    <section className="result-section">
      <h1>Payment</h1>

      {checking && result === null && <p>Checking your payment with Stripe…</p>}

      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {result?.payment_status === "paid" && (
        <div className="card result success">
          <div className="result-icon" aria-hidden="true">
            ✅
          </div>
          <h2>Payment successful</h2>
          <p>
            Order {result.order.id} is paid: {formatPrice(result.order.total_price)}. Your seats
            are confirmed.
          </p>
          <Link to={`/orders/${result.order.id}`} className="button-link">
            View the order
          </Link>
        </div>
      )}

      {result?.payment_status === "pending" && (
        <div className="card result">
          <div className="result-icon" aria-hidden="true">
            ⏳
          </div>
          <h2>Not paid yet</h2>
          <p>Stripe has not confirmed the payment. If you have just paid, check again in a moment.</p>
          <button type="button" onClick={verify} disabled={checking}>
            {checking ? "Checking…" : "Check again"}
          </button>
          <Link to={`/orders/${result.order.id}`}>Back to the order</Link>
        </div>
      )}

      {result?.payment_status === "expired" && (
        <div className="card result warning">
          <div className="result-icon" aria-hidden="true">
            ⚠️
          </div>
          <h2>Payment session expired</h2>
          <p>The payment page was closed without paying. Open the order to try again.</p>
          <Link to={`/orders/${result.order.id}`}>Back to the order</Link>
        </div>
      )}

      {error !== null && (
        <p>
          <Link to="/">← Back to flights</Link>
        </p>
      )}
    </section>
  );
}
