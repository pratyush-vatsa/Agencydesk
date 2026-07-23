import { useEffect, useState } from "react";
import { Building2, Send, RefreshCw, MessageSquare } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";
import ClientLogPanel from "../components/ClientLogPanel";
import ClientDetailModal from "../components/ClientDetailModal";

export default function ClientsAndInvites() {
  const { session } = useAuth();
  const [clients, setClients] = useState([]);
  const [invites, setInvites] = useState([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("agency_member");
  const [inviteClientId, setInviteClientId] = useState("");
  const [activeClientLog, setActiveClientLog] = useState(null);
  const [activeClientDetail, setActiveClientDetail] = useState(null);

  async function load(silent = false) {
    try {
      setClients(await api.listClients(session.access_token));
      setInvites(await api.listInvites(session.access_token));
    } catch (err) { if (!silent) setError(err.message); }
  }
  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 5000);
    return () => clearInterval(interval);
  }, []);

  async function createClient(e) {
    e.preventDefault();
    try {
      await api.createClient(session.access_token, { name });
      setName("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function sendInvite(e) {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      const body = { email: inviteEmail, role: inviteRole };
      if (inviteRole === "client_user") body.client_id = inviteClientId;
      const invite = await api.createInvite(session.access_token, body);
      setNotice(
        invite.email_sent
          ? `Invite emailed to ${inviteEmail}. They'll get a link to set their password.`
          : invite.email_configured
            ? `Couldn't send the email to ${inviteEmail} - copy the link below instead.`
            : `Email sending isn't configured yet (see README) - copy the link below and send it to ${inviteEmail} yourself for now.`
      );
      setInviteEmail("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function resend(invite) {
    setError(""); setNotice("");
    try {
      // Same call as creating a fresh invite - the backend recognizes the
      // existing pending slot (agency + email + role + client) and just
      // refreshes its token instead of creating a duplicate row.
      const res = await api.createInvite(session.access_token, {
        email: invite.email, role: invite.role, client_id: invite.client_id,
      });
      setNotice(
        res.email_sent
          ? `Invite re-emailed to ${invite.email} (same invite, refreshed - not a duplicate).`
          : `Invite refreshed (same invite, not a duplicate) - copy the updated link below.`
      );
      load();
    } catch (err) { setError(err.message); }
  }

  const pending = invites.filter((i) => i.status === "pending");

  return (
    <Shell accent="amber">
      <div className="top-row">
        <div>
          <h1>Clients & invites</h1>
          <p className="muted" style={{ marginTop: 6 }}>{session.agency_name}</p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      <div className="section-title" style={{ marginTop: 0 }}><Building2 size={13} style={{ verticalAlign: -2 }} /> Clients</div>
      <div className="card" style={{ marginBottom: 24 }}>
        {clients.map((c) => (
          <div key={c.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 0" }}>
            <span style={{ cursor: "pointer", textDecoration: "underline" }} onClick={() => setActiveClientDetail(c)}>{c.name}</span>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn secondary" onClick={() => setActiveClientDetail(c)}>Details</button>
              <button className="btn secondary" onClick={() => setActiveClientLog(c)}>
                <MessageSquare size={13} /> Messages & log
              </button>
            </div>
          </div>
        ))}
        {clients.length === 0 && <p className="muted">No clients yet.</p>}
        <form onSubmit={createClient} style={{ display: "flex", gap: 10, marginTop: 12 }}>
          <input placeholder="New client company name" required value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }} />
          <button className="btn">Add client</button>
        </form>
      </div>

      <div className="section-title"><Send size={13} style={{ verticalAlign: -2 }} /> Invite someone</div>
      <form className="card" onSubmit={sendInvite} style={{ marginBottom: 24, maxWidth: 480 }}>
        <div className="field">
          <label>Email</label>
          <input type="email" required value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} />
        </div>
        <div className="field">
          <label>Role</label>
          <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
            <option value="agency_member">Agency member</option>
            <option value="agency_admin">Agency admin</option>
            <option value="client_user">Client contact</option>
          </select>
        </div>
        {inviteRole === "client_user" && (
          <div className="field">
            <label>Client</label>
            <select required value={inviteClientId} onChange={(e) => setInviteClientId(e.target.value)}>
              <option value="">Select a client</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
        )}
        <button className="btn">Send invite</button>
      </form>

      <div className="section-title">Pending invites</div>
      {pending.length === 0 && <p className="muted">Nothing pending.</p>}
      <div style={{ display: "grid", gap: 10 }}>
        {pending.map((inv) => (
          <div key={inv.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
            <div>
              <div style={{ fontWeight: 600 }}>{inv.email}</div>
              <div className="muted">{inv.role.replace("_", " ")}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <code style={{ fontSize: 11, background: "var(--slate-wash)", padding: "5px 8px", borderRadius: 6 }}>
                {window.location.origin}/accept-invite?token={inv.token}
              </code>
              <button className="btn secondary" onClick={() => resend(inv)}><RefreshCw size={13} /> Resend</button>
            </div>
          </div>
        ))}
      </div>
      <p className="muted" style={{ marginTop: 10 }}>
        When SMTP is configured (see the backend README), invites are emailed automatically.
        Otherwise, copy the full link shown above (it's a complete URL you can paste straight into
        a browser or send however you like) to simulate the invited person accepting.
      </p>
      {activeClientLog && (
        <ClientLogPanel client={activeClientLog} onClose={() => setActiveClientLog(null)} />
      )}
      {activeClientDetail && (
        <ClientDetailModal client={activeClientDetail} onClose={() => setActiveClientDetail(null)} onChanged={load} />
      )}
    </Shell>
  );
}
