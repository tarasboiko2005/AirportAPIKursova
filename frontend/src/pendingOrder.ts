// Remembers which order the customer is paying while they are away on the Stripe page, so the
// "payment cancelled" page can send them back to it (Stripe's cancel address is fixed and
// cannot carry the order number). sessionStorage is per tab and cleared when the tab closes.

const NAME = "airport.payingOrder";

export function rememberPayingOrder(orderId: number): void {
  sessionStorage.setItem(NAME, String(orderId));
}

export function recallPayingOrder(): number | null {
  const value = sessionStorage.getItem(NAME);
  return value === null ? null : Number(value);
}
