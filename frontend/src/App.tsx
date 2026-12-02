import { Navigate, Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { RequireKey } from "./components/RequireKey";
import { BookingPage } from "./pages/BookingPage";
import { FlightsPage } from "./pages/FlightsPage";
import { KeyPage } from "./pages/KeyPage";
import { OrderPage } from "./pages/OrderPage";

export function App() {
  return (
    <Routes>
      <Route path="/key" element={<KeyPage />} />
      {/* Everything inside needs a saved API key; RequireKey redirects to /key without one. */}
      <Route element={<RequireKey />}>
        <Route element={<Layout />}>
          <Route path="/" element={<FlightsPage />} />
          <Route path="/flights/:flightId" element={<BookingPage />} />
          <Route path="/orders/:orderId" element={<OrderPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
