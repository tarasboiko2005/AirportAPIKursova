import { Navigate, Outlet } from "react-router";

import { useKey } from "../auth/KeyContext";

export function RequireKey() {
  const { apiKey } = useKey();
  return apiKey === null ? <Navigate to="/key" replace /> : <Outlet />;
}
