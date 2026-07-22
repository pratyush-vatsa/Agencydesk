import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";

export default function Shell({ children }) {
  const { session, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="wordmark"><span className="dot" /> AgencyDesk</div>
        <nav>
          <NavLink to="/" end className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>Projects</NavLink>
          {session?.role === "agency_admin" && (
            <NavLink to="/clients" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>Clients & invites</NavLink>
          )}
        </nav>
        <div className="ctx-card">
          <div>{session?.agency_name}</div>
          {session?.client_name && <div className="muted">as {session.client_name}</div>}
          <span className="role-badge">{session?.role.replace("_", " ")}</span>
          <button className="switch" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
