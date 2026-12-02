// Shapes of the JSON the backend returns. They mirror the Pydantic schemas in backend/api/schemas.

export interface Airport {
  id: number;
  name: string;
  iata_code: string;
  city: string;
  country_id: number;
  latitude: number;
  longitude: number;
}

export interface Flight {
  id: number;
  flight_number: string;
  origin_id: number;
  destination_id: number;
  airplane_id: number;
  // ISO 8601 strings in UTC, e.g. "2026-12-04T06:00:00Z".
  departure_time: string;
  arrival_time: string;
  // The backend sends money as a string ("89.00") so no precision is lost on the way.
  price: string;
}

export type TicketStatus = "available" | "booked" | "sold";

export interface Ticket {
  id: number;
  flight_id: number;
  seat: string; // e.g. "12A": row number followed by a letter
  price: string;
  status: TicketStatus;
}

export type OrderStatus = "booked" | "paid" | "expired" | "cancelled";

export interface Order {
  id: number;
  status: OrderStatus;
  total_price: string;
  created_at: string;
  expires_at: string;
  // Empty once the order is cancelled or expired: its seats were given back.
  tickets: Ticket[];
}

export type PaymentStatus = "pending" | "paid" | "expired";

export interface CheckoutSession {
  payment_id: number;
  order_id: number;
  session_id: string;
  amount: string;
  status: PaymentStatus;
  // The Stripe page where the customer enters the card.
  checkout_url: string;
}

export interface VerifyResult {
  session_id: string;
  payment_status: PaymentStatus;
  order: Order;
}

export interface Weather {
  airport_iata: string;
  city: string;
  temperature_c: number;
  wind_speed_kmh: number;
  weather_code: number;
  // Text for the WMO weather code, e.g. "Overcast" (made by the backend).
  description: string;
  observed_at: string;
  source: string;
}
