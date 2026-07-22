import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import Logo from "./Logo";

export default function Shell({ children }) {
  const { session, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login");
  }

  const initial = session?.name ? session.name.trim()[0].toUpperCase() : "?";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="wordmark"><Logo size={22} /> AgencyDesk</div>
        <nav>
          <NavLink to="/" end className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>Projects</NavLink>
          {session?.role === "agency_admin" && (
            <>
              <NavLink to="/clients" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>Clients & invites</NavLink>
              <NavLink to="/team" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>Team</NavLink>
            </>
          )}
        </nav>
        <div className="ctx-card">
          <div className="user-row">
            <div className="avatar">{initial}</div>
            <div>
              <div className="user-name">{session?.name || "Signed in"}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>{session?.agency_name}</div>
            </div>
          </div>
          {session?.client_name && <div className="muted">as {session.client_name}</div>}
          <span className="role-badge">{session?.role.replace("_", " ")}</span>
          <button className="switch" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
