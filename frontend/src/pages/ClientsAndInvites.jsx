import { useEffect, useState } from "react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function ClientsAndInvites() {
  const { session } = useAuth();
  const [clients, setClients] = useState([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("agency_member");
  const [inviteClientId, setInviteClientId] = useState("");
  const [lastInvite, setLastInvite] = useState(null);

  async function load() {
    try { setClients(await api.listClients(session.access_token)); }
    catch (err) { setError(err.message); }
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
    try {
      const body = { email: inviteEmail, role: inviteRole };
      if (inviteRole === "client_user") body.client_id = inviteClientId;
      const invite = await api.createInvite(session.access_token, body);
      setLastInvite(invite);
    } catch (err) { setError(err.message); }
  }

  return (
    <Shell>
      <h1>Clients & invites</h1>
      {error && <div className="error-banner">{error}</div>}

      <div className="section-title">Clients</div>
      <div className="card" style={{ marginBottom: 20 }}>
        {clients.map((c) => <div key={c.id} style={{ padding: "6px 0" }}>{c.name}</div>)}
        <form onSubmit={createClient} style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <input placeholder="New client company name" required value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
          <button className="btn">Add client</button>
        </form>
      </div>

      <div className="section-title">Invite someone</div>
      <form className="card" onSubmit={sendInvite}>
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

      {lastInvite && (
        <div className="card" style={{ marginTop: 16 }}>
          <p className="muted">
            Invite ready for <strong>{lastInvite.email}</strong>. In a real deployment this link
            would be emailed; here, share it directly (sending it again for the same person/role
            just refreshes this same invite instead of creating a duplicate):
          </p>
          <code style={{ display: "block", background: "var(--slate-wash)", padding: 10, borderRadius: 6, wordBreak: "break-all" }}>
            /accept-invite?token={lastInvite.token}
          </code>
        </div>
      )}
    </Shell>
  );
}
