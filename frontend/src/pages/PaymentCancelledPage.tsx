import { Link } from "react-router";

import { recallPayingOrder } from "../pendingOrder";

export function PaymentCancelledPage() {
  const orderId = recallPayingOrder();

  return (
    <section>
      <h1>Payment cancelled</h1>
      <div className="card">
        <p>You left the payment page, nothing was charged.</p>
        <p className="hint">
          The seats stay reserved until the 15-minute timer on the order runs out.
        </p>
        {orderId !== null && <Link to={`/orders/${orderId}`}>Back to the order</Link>}
        <Link to="/">Back to flights</Link>
      </div>
    </section>
  );
}
