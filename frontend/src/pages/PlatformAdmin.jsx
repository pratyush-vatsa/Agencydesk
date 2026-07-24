import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Ban, CheckCircle2, LogOut } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Logo from "../components/Logo";

export default function PlatformAdmin() {
  const { platformToken, logout } = useAuth();
  const [agencies, setAgencies] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");
  const [suspendingId, setSuspendingId] = useState(null);
  const [reason, setReason] = useState("");
  const navigate = useNavigate();

  async function load() {
    try {
      setAgencies(await api.listPlatformAgencies(platformToken));
      setStats(await api.getPlatformStats(platformToken));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    if (!platformToken) { navigate("/login"); return; }
    load();
  }, [platformToken]);

  async function suspend(agencyId) {
    try {
      await api.suspendAgency(platformToken, agencyId, reason);
      setSuspendingId(null);
      setReason("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function unsuspend(agencyId) {
    try {
      await api.unsuspendAgency(platformToken, agencyId);
      load();
    } catch (err) { setError(err.message); }
  }

  function handleLogout() {
    logout();
    navigate("/login");
  }

  if (!platformToken) return null;

  return (
    <div style={{ minHeight: "100vh", background: "var(--paper)" }}>
      <div style={{ background: "var(--ink)", padding: "18px 40px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, color: "#fff" }}>
          <Logo size={22} />
          <span style={{ fontFamily: "var(--font-display)", fontWeight: 700 }}>AgencyDesk</span>
          <span className="pill" style={{ background: "rgba(255,255,255,0.15)", color: "#fff" }}>Platform Admin</span>
        </div>
        <button className="btn secondary" onClick={handleLogout}><LogOut size={13} /> Sign out</button>
      </div>

      <div className="main page-plum" style={{ maxWidth: 1100, margin: "0 auto" }}>
        <h1 style={{ marginBottom: 24 }}>Platform overview</h1>
        {error && <div className="error-banner">{error}</div>}

        {stats && (
          <div className="stat-row">
            <div className="stat"><div className="num">{stats.total_agencies}</div><div className="label">Agencies</div></div>
            <div className="stat"><div className="num">{stats.suspended_agencies}</div><div className="label">Suspended</div></div>
            <div className="stat"><div className="num">{stats.total_users}</div><div className="label">Users</div></div>
            <div className="stat"><div className="num">{stats.total_clients}</div><div className="label">Clients</div></div>
            <div className="stat"><div className="num">{stats.total_projects}</div><div className="label">Projects</div></div>
            <div className="stat"><div className="num">{stats.total_tasks}</div><div className="label">Tasks</div></div>
          </div>
        )}

        <div className="section-title" style={{ marginTop: 0 }}><Building2 size={13} style={{ verticalAlign: -2 }} /> Agencies</div>
        {agencies === null && <p className="muted"><span className="spinner"></span>Loading...</p>}

        <div style={{ display: "grid", gap: 12 }}>
          {agencies?.map((a) => (
            <div key={a.id} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontWeight: 600 }}>{a.name}</span>
                    <span className="pill">{a.plan}</span>
                    {a.suspended && <span className="vis-tag internal">Suspended{a.suspended_reason ? `: ${a.suspended_reason}` : ""}</span>}
                  </div>
                  <p className="muted" style={{ marginTop: 6, fontSize: 12.5 }}>
                    {a.seats_used}/{a.seat_limit} seats · {a.client_count} clients · {a.project_count} projects
                    {a.subscription_status && ` · ${a.subscription_status}`}
                  </p>
                </div>
                {a.suspended ? (
                  <button className="btn" onClick={() => unsuspend(a.id)}><CheckCircle2 size={13} /> Unsuspend</button>
                ) : suspendingId === a.id ? (
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <input placeholder="Reason (optional)" value={reason} onChange={(e) => setReason(e.target.value)}
                           style={{ border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px", fontSize: 12.5 }} />
                    <button className="btn danger" onClick={() => suspend(a.id)}>Confirm</button>
                    <button className="btn secondary" onClick={() => setSuspendingId(null)}>Cancel</button>
                  </div>
                ) : (
                  <button className="btn secondary" onClick={() => setSuspendingId(a.id)}><Ban size={13} /> Suspend</button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
