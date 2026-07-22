import { useEffect, useState } from "react";
import { UserX, Check, X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function Team() {
  const { session } = useAuth();
  const [members, setMembers] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirmingId, setConfirmingId] = useState(null);

  async function load() {
    try {
      setMembers(await api.listTeamMembers(session.access_token));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function remove(userId, name) {
    setError("");
    setNotice("");
    try {
      const res = await api.removeAgencyMember(session.access_token, userId);
      setConfirmingId(null);
      const count = res.tasks_reopened;
      setNotice(
        count > 0
          ? `${name} was removed. ${count} task${count === 1 ? "" : "s"} previously assigned to them ${count === 1 ? "was" : "were"} automatically unassigned, with a note left on each so the team knows to pick it back up.`
          : `${name} was removed. They had no tasks currently assigned.`
      );
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Shell accent="plum">
      <div className="top-row">
        <div>
          <h1>Team</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            Everyone with staff access to {session.agency_name}. Removing someone here revokes
            their login immediately and auto-unassigns any tasks still on their plate.
          </p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      {members === null && <p className="muted">Loading...</p>}

      <div style={{ display: "grid", gap: 12 }}>
        {members?.map((m) => (
          <div key={m.user_id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
            <div>
              <div style={{ fontWeight: 600 }}>{m.name}</div>
              <div className="muted">{m.email}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span className="pill">{m.role.replace("_", " ")}</span>
              {m.status === "removed" ? (
                <span className="vis-tag internal">Removed</span>
              ) : m.user_id === session.user_id ? (
                <span className="muted" style={{ fontSize: 12 }}>You</span>
              ) : confirmingId === m.user_id ? (
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn danger" onClick={() => remove(m.user_id, m.name)}><Check size={13} /> Confirm remove</button>
                  <button className="btn secondary" onClick={() => setConfirmingId(null)}><X size={13} /> Cancel</button>
                </div>
              ) : (
                <button className="btn secondary" onClick={() => setConfirmingId(m.user_id)}><UserX size={13} /> Remove</button>
              )}
            </div>
          </div>
        ))}
      </div>
    </Shell>
  );
}
