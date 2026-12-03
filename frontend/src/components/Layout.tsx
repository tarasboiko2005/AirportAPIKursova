import { Link, NavLink, Outlet } from "react-router";

import { AssistantWidget } from "./AssistantWidget";

export function Layout() {
  return (
    <>
      <header className="header">
        <Link to="/" className="brand">
          <span className="brand-icon" aria-hidden="true">
            ✈
          </span>
          Airport
        </Link>
        <nav className="nav">
          <NavLink to="/" end>
            Flights
          </NavLink>
          <NavLink to="/orders">My orders</NavLink>
        </nav>
        <Link to="/key" className="header-key">
          Change key
        </Link>
      </header>
      <main className="page">
        <Outlet />
      </main>
      <AssistantWidget />
    </>
  );
}
