import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Ban, CheckCircle2, LogOut, Save, Trash2, Shield, UserMinus } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Logo from "../components/Logo";

export default function PlatformAdmin() {
  const { platformToken, session, logout } = useAuth();
  const [agencies, setAgencies] = useState(null);
  const [stats, setStats] = useState(null);
  const [superadmins, setSuperadmins] = useState(null);
  const [revoking, setRevoking] = useState(null);
  const [error, setError] = useState("");
  const [suspendingId, setSuspendingId] = useState(null);
  const [reason, setReason] = useState("");
  const [detailId, setDetailId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [planForm, setPlanForm] = useState({ plan: "", seat_limit: "" });
  const [editingPlan, setEditingPlan] = useState(false);
  const navigate = useNavigate();

  async function load(silent = false) {
    try {
      setAgencies(await api.listPlatformAgencies(platformToken));
      setStats(await api.getPlatformStats(platformToken));
      setSuperadmins(await api.listSuperadmins(platformToken));
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  async function revokeSuperadmin(userId, isSelf) {
    const warning = isSelf
      ? "Revoke your own superadmin access? You'll immediately drop back to being a normal agency member, with zero platform-admin access - you'd need another superadmin to grant it back."
      : "Revoke this person's superadmin access? They'll immediately drop back to being a normal agency member, with zero platform-admin access.";
    if (!window.confirm(warning)) return;
    setRevoking(userId);
    try {
      await api.revokeSuperadmin(platformToken, userId);
      if (isSelf) {
        // No superadmin access left on this session at all - nothing
        // platform-related to show anymore, so send them out cleanly
        // rather than leave them staring at a dashboard they can no
        // longer actually use.
        handleLogout();
        return;
      }
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setRevoking(null);
    }
  }

  useEffect(() => {
    if (!platformToken) { navigate("/login"); return; }
    load();
    const interval = setInterval(() => {
      load(true);
      if (detailId) refreshDetailSilently(detailId);
    }, 5000);
    return () => clearInterval(interval);
  }, [platformToken, detailId]);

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

  async function deletePermanently(agencyId, agencyName) {
    if (!window.confirm(
      `Permanently delete "${agencyName}"? This removes EVERYTHING - every project, task, client, ` +
      `message, and billing record - and cannot be undone. This is different from suspending.`
    )) return;
    try {
      await api.deleteAgencyPermanently(platformToken, agencyId);
      setDetailId(null);
      load();
    } catch (err) { setError(err.message); }
  }

  async function openDetail(agencyId) {
    setDetailId(agencyId);
    setDetail(null);
    setEditingPlan(false);
    try {
      const d = await api.getPlatformAgencyDetail(platformToken, agencyId);
      setDetail(d);
      setPlanForm({ plan: d.plan, seat_limit: d.seat_limit });
    } catch (err) { setError(err.message); }
  }

  async function refreshDetailSilently(agencyId) {
    // Unlike openDetail, this never flashes the loading state and never
    // resets an in-progress plan edit - it exists specifically so the
    // detail panel picks up changes made elsewhere (e.g. the agency admin
    // updating their own branding) without the operator needing to close
    // and reopen it.
    try {
      const d = await api.getPlatformAgencyDetail(platformToken, agencyId);
      setDetail(d);
    } catch {
      // A transient failure here shouldn't disrupt whatever the operator
      // is currently looking at.
    }
  }

  async function savePlan() {
    try {
      await api.overrideAgencyPlan(platformToken, detailId, {
        plan: planForm.plan, seat_limit: Number(planForm.seat_limit),
      });
      await openDetail(detailId);
      setEditingPlan(false);
      load();
    } catch (err) { setError(err.message); }
  }

  function handleLogout() {
    logout();
    navigate("/login");
  }

  if (!platformToken) return null;

  const initial = session?.name ? session.name.trim()[0].toUpperCase() : "P";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-top-row">
          <div className="wordmark">
            <Logo size={22} /> AgencyDesk
          </div>
        </div>
        <nav>
          <div className="navlink active">
            <Shield size={16} /> Platform Admin
          </div>
        </nav>
        <div className="ctx-card">
          <div className="user-row">
            <div className="avatar">{initial}</div>
            <div>
              <div className="user-name">{session?.name || "Signed in"}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>Platform operator</div>
            </div>
          </div>
          <span className="role-badge">platform admin</span>
          <button className="switch" onClick={handleLogout}><LogOut size={13} /> Sign out</button>
        </div>
      </aside>
      <main className="main page-plum">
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

        <div className="section-title" style={{ marginTop: 0 }}><Shield size={13} style={{ verticalAlign: -2 }} /> Superadmins</div>
        <p className="muted" style={{ marginBottom: 12, fontSize: 12.5 }}>
          Anyone with superadmin access can see and manage every agency on the platform. If someone wants to step
          away from that and just run their own agency instead, revoking here drops them straight back to an
          ordinary agency member - with zero platform access left. You can't revoke the last remaining superadmin;
          make sure someone else has access first.
        </p>
        <div style={{ display: "grid", gap: 8, marginBottom: 24 }}>
          {superadmins === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
          {superadmins?.map((s) => (
            <div key={s.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "12px 16px" }}>
              <div>
                <span style={{ fontWeight: 600, fontSize: 13.5 }}>{s.name}</span>
                {s.is_you && <span className="pill" style={{ marginLeft: 8 }}>You</span>}
                <div className="muted" style={{ fontSize: 12 }}>{s.email}</div>
              </div>
              <button
                className="btn secondary"
                disabled={revoking === s.id || superadmins.length <= 1}
                onClick={() => revokeSuperadmin(s.id, s.is_you)}
                title={superadmins.length <= 1 ? "Can't revoke the last remaining superadmin" : ""}
              >
                <UserMinus size={13} /> {revoking === s.id ? "Revoking..." : s.is_you ? "Step down" : "Revoke access"}
              </button>
            </div>
          ))}
        </div>

        <div className="section-title" style={{ marginTop: 0 }}><Building2 size={13} style={{ verticalAlign: -2 }} /> Agencies</div>
        {agencies === null && <p className="muted"><span className="spinner"></span>Loading...</p>}

        <div style={{ display: "grid", gap: 12 }}>
          {agencies?.map((a) => (
            <div key={a.id} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
                <div style={{ cursor: "pointer" }} onClick={() => openDetail(a.id)}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontWeight: 600, textDecoration: "underline" }}>{a.name}</span>
                    <span className="pill">{a.plan}</span>
                    {a.is_your_agency && (
                      <span className="pill" style={{ background: "var(--danger)", color: "#fff", fontWeight: 800 }}>Your agency</span>
                    )}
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
                <button
                  className="btn danger"
                  disabled={a.is_your_agency}
                  title={a.is_your_agency ? "Can't delete your own agency from here - step down from superadmin first, then close it from its own settings" : ""}
                  onClick={() => deletePermanently(a.id, a.name)}
                >
                  <Trash2 size={13} /> Delete permanently
                </button>
              </div>

              {detailId === a.id && (
                <div style={{ marginTop: 18, paddingTop: 18, borderTop: "1px solid var(--line)" }}>
                  {!detail && <p className="muted"><span className="spinner"></span>Loading detail...</p>}
                  {detail && (
                    <>
                      <div className="section-title" style={{ marginTop: 0 }}>Agency details</div>
                      <div className="responsive-grid-3" style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, marginBottom: 18, fontSize: 12.5 }}>
                        <div><span className="muted">Domain</span><br />{detail.email_domain || "—"}</div>
                        <div><span className="muted">Industry</span><br />{detail.industry || "—"}</div>
                        <div><span className="muted">Company size</span><br />{detail.company_size || "—"}</div>
                        <div><span className="muted">Website</span><br />{detail.website || "—"}</div>
                        <div><span className="muted">Phone</span><br />{detail.phone || "—"}</div>
                        <div><span className="muted">Created</span><br />{new Date(detail.created_at).toLocaleDateString()}</div>
                      </div>

                      <div className="responsive-grid-3" style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 20 }}>
                        <div>
                          <div className="section-title" style={{ marginTop: 0 }}>Staff</div>
                          {detail.members.map((m) => (
                            <div key={m.user_id} style={{ fontSize: 12.5, marginBottom: 4 }}>
                              {m.name} <span className="muted">· {m.role.replace("_", " ")} · {m.status}</span>
                            </div>
                          ))}
                        </div>
                        <div>
                          <div className="section-title" style={{ marginTop: 0 }}>Clients</div>
                          {detail.clients.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>None yet</p>}
                          {detail.clients.map((c) => <div key={c.id} style={{ fontSize: 12.5, marginBottom: 4 }}>{c.name}</div>)}
                        </div>
                        <div>
                          <div className="section-title" style={{ marginTop: 0 }}>Projects</div>
                          {detail.projects.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>None yet</p>}
                          {detail.projects.map((p) => (
                            <div key={p.id} style={{ fontSize: 12.5, marginBottom: 4 }}>{p.name} <span className="muted">· {p.client_name}</span></div>
                          ))}
                        </div>
                      </div>

                      {detail.billing_history.length > 0 && (
                        <>
                          <div className="section-title">Billing history</div>
                          <table className="data-table" style={{ marginBottom: 14 }}>
                            <thead>
                              <tr>
                                <th>Payment ID</th>
                                <th>Plan</th>
                                <th>Amount</th>
                                <th>Date</th>
                              </tr>
                            </thead>
                            <tbody>
                              {detail.billing_history.map((b) => (
                                <tr key={b.payment_id}>
                                  <td>{b.payment_id}</td>
                                  <td>{b.plan}</td>
                                  <td>${(b.amount_cents / 100).toFixed(2)}</td>
                                  <td>{new Date(b.paid_at).toLocaleDateString()}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </>
                      )}

                      <div className="section-title">Manual plan override</div>
                      <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>
                        For support gestures or deployments without Stripe configured - sets the plan/seat limit directly.
                      </p>
                      {!editingPlan ? (
                        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                          <span className="pill">{detail.plan}</span>
                          <span className="muted" style={{ fontSize: 12.5 }}>{detail.seat_limit} seats</span>
                          <button className="btn secondary" onClick={() => setEditingPlan(true)}>Edit</button>
                          <button className="btn secondary" onClick={() => setDetailId(null)}>Close</button>
                        </div>
                      ) : (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                          <select value={planForm.plan} onChange={(e) => setPlanForm({ ...planForm, plan: e.target.value })}>
                            <option value="free">free</option>
                            <option value="pro">pro</option>
                            <option value="enterprise">enterprise</option>
                          </select>
                          <input type="number" min="1" value={planForm.seat_limit}
                                 onChange={(e) => setPlanForm({ ...planForm, seat_limit: e.target.value })}
                                 style={{ width: 90, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
                          <button className="btn" onClick={savePlan}><Save size={13} /> Save</button>
                          <button className="btn secondary" onClick={() => setEditingPlan(false)}>Cancel</button>
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}