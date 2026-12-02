import type { OrderStatus } from "./api/types";

export const STATUS_TEXT: Record<OrderStatus, string> = {
  booked: "Waiting for payment",
  paid: "Paid",
  expired: "Expired",
  cancelled: "Cancelled",
};
