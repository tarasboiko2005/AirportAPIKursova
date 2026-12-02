import { Link, NavLink, Outlet } from "react-router";

export function Layout() {
  return (
    <>
      <header className="header">
        <Link to="/" className="brand">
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
    </>
  );
}
