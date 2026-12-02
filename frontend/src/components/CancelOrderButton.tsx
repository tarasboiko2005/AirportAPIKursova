import { useState } from "react";

import { ApiError } from "../api/client";
import type { Order } from "../api/types";
import { useKey } from "../auth/KeyContext";

interface Props {
  orderId: number;
  // Called with the cancelled order the server returns (it is kept, only its status changes).
  onCancelled: (order: Order) => void;
}

export function CancelOrderButton({ orderId, onCancelled }: Props) {
  const { request } = useKey();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleClick() {
    if (!window.confirm("Cancel this order? The seats will be released.")) return;
    setBusy(true);
    setError(null);
    try {
      onCancelled(await request<Order>(`/orders/${orderId}`, { method: "DELETE" }));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="danger" onClick={handleClick} disabled={busy}>
        {busy ? "Cancelling…" : "Cancel order"}
      </button>
      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
