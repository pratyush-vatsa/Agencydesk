import { useEffect, useState } from "react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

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

  async function load() {
    try {
      setClients(await api.listClients(session.access_token));
      setInvites(await api.listInvites(session.access_token));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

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
      await api.createInvite(session.access_token, body);
      setNotice(`Invite ready for ${inviteEmail}.`);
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
      await api.createInvite(session.access_token, {
        email: invite.email, role: invite.role, client_id: invite.client_id,
      });
      setNotice(`Invite resent to ${invite.email} (same invite, refreshed - not a duplicate).`);
      load();
    } catch (err) { setError(err.message); }
  }

  const pending = invites.filter((i) => i.status === "pending");

  return (
    <Shell>
      <h1>Clients & invites</h1>
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 16, borderColor: "var(--teal)" }}>{notice}</div>}

      <div className="section-title">Clients</div>
      <div className="card" style={{ marginBottom: 20 }}>
        {clients.map((c) => <div key={c.id} style={{ padding: "6px 0" }}>{c.name}</div>)}
        {clients.length === 0 && <p className="muted">No clients yet.</p>}
        <form onSubmit={createClient} style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <input placeholder="New client company name" required value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
          <button className="btn">Add client</button>
        </form>
      </div>

      <div className="section-title">Invite someone</div>
      <form className="card" onSubmit={sendInvite} style={{ marginBottom: 20 }}>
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
      <div style={{ display: "grid", gap: 8 }}>
        {pending.map((inv) => (
          <div key={inv.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <div style={{ fontWeight: 600 }}>{inv.email}</div>
              <div className="muted">{inv.role.replace("_", " ")}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <code style={{ fontSize: 11, background: "var(--slate-wash)", padding: "3px 6px", borderRadius: 4 }}>
                /accept-invite?token={inv.token}
              </code>
              <button className="btn secondary" onClick={() => resend(inv)}>Resend</button>
            </div>
          </div>
        ))}
      </div>
      <p className="muted" style={{ marginTop: 10 }}>
        There's no real email sending here (this is a take-home, not a mail server) - copy the
        link above and open it yourself to simulate the invited person accepting.
      </p>
    </Shell>
  );
}
