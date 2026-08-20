import { NavLink, useNavigate, useLocation } from "react-router-dom";
import { FolderKanban, Users, Mail, LogOut, ClipboardList, MessageCircle, MessagesSquare, ArrowLeft, CreditCard, ShieldCheck, Landmark, Plug, User } from "lucide-react";
import { useAuth } from "../AuthContext";
import Logo from "./Logo";
import NotificationBell from "./NotificationBell";

// Each page picks its own accent so the app doesn't feel like one flat
// palette repeated forever - the layout/spacing/shadow language stays
// consistent, only the accent color shifts.
export default function Shell({ children, accent = "teal" }) {
  const { session, logout, enterPlatform } = useAuth();
  const brandName = session?.brand_name || "AgencyDesk";
  const logoUrl = session?.logo_url;
  const navigate = useNavigate();
  const location = useLocation();

  function handleLogout() {
    logout();
    navigate("/login");
  }

  async function goToPlatform() {
    await enterPlatform();
    navigate("/platform");
  }

  const initial = session?.name ? session.name.trim()[0].toUpperCase() : "?";
  const isHome = location.pathname === "/";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-top-row">
          <div className="wordmark">
            {!session?.is_superadmin && logoUrl ? (
              <img src={`${import.meta.env.VITE_API_URL || "http://localhost:8000"}${logoUrl}`}
                   alt={brandName} style={{ height: 22, borderRadius: 4 }} />
            ) : (
              <Logo size={22} />
            )}
            {" "}{session?.is_superadmin ? "AgencyDesk" : brandName}
          </div>
          <NotificationBell />
        </div>
                <nav>
          {session?.is_superadmin ? (
            <div className="navlink" onClick={goToPlatform}>
              <Landmark size={16} /> Platform Admin
            </div>
          ) : (
            <>
              <NavLink to="/" end className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                <FolderKanban size={16} /> Projects
              </NavLink>
              {session?.role !== "client_user" && (
                <>
                  <NavLink to="/team-chat" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <MessagesSquare size={16} /> Team chat
                  </NavLink>
                  <NavLink to="/direct-messages" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <MessageCircle size={16} /> Private messages
                  </NavLink>
                </>
              )}
              {session?.role === "agency_admin" && (
                <>
                  <NavLink to="/clients" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <Mail size={16} /> Clients & invites
                  </NavLink>
                  <NavLink to="/team" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <Users size={16} /> Team
                  </NavLink>
                  <NavLink to="/intake-forms" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <ClipboardList size={16} /> Intake forms
                  </NavLink>
                  <NavLink to="/billing" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <CreditCard size={16} /> Billing
                  </NavLink>
                  <NavLink to="/integrations" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                    <Plug size={16} /> Integrations
                  </NavLink>
                </>
              )}
              <NavLink to="/account" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                <User size={16} /> Account details
              </NavLink>
              <NavLink to="/security" className={({ isActive }) => "navlink" + (isActive ? " active" : "")}>
                <ShieldCheck size={16} /> Security
              </NavLink>
            </>
          )}
        </nav>
        <div className="ctx-card">
          <div className="user-row">
                        <div className="avatar">{initial}</div>
            <div>
              <div className="user-name">{session?.name || "Signed in"}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {session?.is_superadmin ? "Platform operator" : session?.agency_name}
              </div>
            </div>
          </div>
          {session?.client_name && <div className="muted">as {session.client_name}</div>}
          <span className="role-badge">{session?.is_superadmin ? "platform admin" : session?.role.replace("_", " ")}</span>
          <button className="switch" onClick={handleLogout}><LogOut size={13} /> Sign out</button>
        </div>
      </aside>
      <main className={`main page-${accent}`}>
        {!isHome && (
          <button className="back-link" onClick={() => navigate(-1)}>
            <ArrowLeft size={14} /> Back
          </button>
        )}
        {children}
      </main>
    </div>
  );
}
