import { Link } from "react-router";

import { recallPayingOrder } from "../pendingOrder";

export function PaymentCancelledPage() {
  const orderId = recallPayingOrder();

  return (
    <section className="result-section">
      <h1>Payment cancelled</h1>
      <div className="card result warning">
        <div className="result-icon" aria-hidden="true">
          ⚠️
        </div>
        <p>You left the payment page, nothing was charged.</p>
        <p className="hint">
          The seats stay reserved until the 15-minute timer on the order runs out.
        </p>
        {orderId !== null && (
          <Link to={`/orders/${orderId}`} className="button-link">
            Back to the order
          </Link>
        )}
        <Link to="/">Back to flights</Link>
      </div>
    </section>
  );
}
