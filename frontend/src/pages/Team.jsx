import { useEffect, useState } from "react";
import { UserX, PauseCircle, X, ShieldCheck } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function Team() {
  const { session } = useAuth();
  const [members, setMembers] = useState(null);
  const [error, setError] = useState("");
  const [editingEmployeeId, setEditingEmployeeId] = useState(null);
  const [employeeIdInput, setEmployeeIdInput] = useState("");
  const [departmentInput, setDepartmentInput] = useState("");
  const [notice, setNotice] = useState("");
  const [actionMenuFor, setActionMenuFor] = useState(null);

  async function load() {
    try {
      setMembers(await api.listTeamMembers(session.access_token));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function applyAction(userId, name, mode) {
    setError("");
    setNotice("");
    try {
      const res = await api.removeAgencyMember(session.access_token, userId, mode);
      setActionMenuFor(null);
      const count = res.tasks_reopened;
      const verb = mode === "standby" ? "put on standby" : "removed";
      setNotice(
        count > 0
          ? `${name} was ${verb}. ${count} task${count === 1 ? "" : "s"} previously assigned to them ${count === 1 ? "was" : "were"} automatically unassigned, with a note left on each so the team knows to pick it back up.`
          : `${name} was ${verb}. They had no tasks currently assigned.`
      );
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function changeRole(userId, role) {
    setError("");
    try {
      await api.changeMemberRole(session.access_token, userId, role);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function saveEmployeeRecord(e, userId) {
    e.preventDefault();
    setError("");
    try {
      await api.setEmployeeRecord(session.access_token, userId, {
        employee_id: employeeIdInput || null, department: departmentInput || null,
      });
      setEditingEmployeeId(null);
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
            Everyone with staff access to {session.agency_name}.
          </p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      {members === null && <p className="muted"><span className="spinner"></span>Loading...</p>}

      <div style={{ display: "grid", gap: 12 }}>
        {members?.map((m) => (
          <div key={m.user_id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
            <div>
              <div style={{ fontWeight: 600 }}>{m.name}</div>
              <div className="muted">{m.email}</div>
              {(m.job_title || m.department || m.employee_id) && (
                <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                  {m.job_title && m.job_title}{m.job_title && m.department && " · "}
                  {m.department && m.department}
                  {m.employee_id && ` · ID: ${m.employee_id}`}
                </div>
              )}
              {m.status === "active" && m.user_id !== session.user_id && (
                editingEmployeeId === m.user_id ? (
                  <form onSubmit={(e) => saveEmployeeRecord(e, m.user_id)} style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 }}>
                    <input placeholder="EMP-042" value={employeeIdInput} onChange={(e) => setEmployeeIdInput(e.target.value)}
                           style={{ width: 90, border: "1px solid var(--line)", borderRadius: 6, padding: "3px 6px", fontSize: 11.5 }} />
                    <input placeholder="Department" value={departmentInput} onChange={(e) => setDepartmentInput(e.target.value)}
                           style={{ width: 110, border: "1px solid var(--line)", borderRadius: 6, padding: "3px 6px", fontSize: 11.5 }} />
                    <button className="btn secondary" style={{ padding: "2px 8px", fontSize: 11.5 }}>Save</button>
                    <button type="button" className="btn secondary" style={{ padding: "2px 8px", fontSize: 11.5 }}
                            onClick={() => setEditingEmployeeId(null)}>Cancel</button>
                  </form>
                ) : (
                  <button className="btn secondary" style={{ padding: "2px 8px", fontSize: 11, marginTop: 6 }}
                          onClick={() => { setEditingEmployeeId(m.user_id); setEmployeeIdInput(m.employee_id || ""); setDepartmentInput(m.department || ""); }}>
                    Set employee ID / department
                  </button>
                )
              )}
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {m.status === "removed" && <span className="vis-tag internal">Removed</span>}
              {m.status === "standby" && <span className="pill priority-medium">Standby</span>}
              {m.status === "active" && m.user_id !== session.user_id ? (
                <select value={m.role} onChange={(e) => changeRole(m.user_id, e.target.value)}
                        style={{ border: "1px solid var(--line)", borderRadius: 6, padding: "5px 8px", fontSize: 12.5 }}>
                  <option value="agency_member">agency member</option>
                  <option value="agency_admin">agency admin</option>
                </select>
              ) : (
                <span className="pill">{m.role.replace("_", " ")}</span>
              )}

              {m.user_id === session.user_id ? (
                <span className="muted" style={{ fontSize: 12 }}><ShieldCheck size={13} style={{ verticalAlign: -2 }} /> You</span>
              ) : m.status === "removed" ? null : actionMenuFor === m.user_id ? (
                <div style={{ display: "flex", gap: 6 }}>
                  <button className="btn secondary" onClick={() => applyAction(m.user_id, m.name, "standby")}>
                    <PauseCircle size={13} /> Standby
                  </button>
                  <button className="btn danger" onClick={() => applyAction(m.user_id, m.name, "remove")}>
                    <UserX size={13} /> Remove fully
                  </button>
                  <button className="btn secondary" onClick={() => setActionMenuFor(null)}><X size={13} /></button>
                </div>
              ) : (
                <button className="btn secondary" onClick={() => setActionMenuFor(m.user_id)}>
                  {m.status === "standby" ? "Manage" : "Remove"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="card" style={{ marginTop: 24 }}>
        <div className="section-title" style={{ marginTop: 0 }}>What's the difference?</div>
        <p className="muted" style={{ marginBottom: 8 }}>
          <strong>Standby</strong> - they keep their login and can still see the agency, but every
          project assignment is cleared. They'll see an empty workspace until you assign them to
          something again, which brings them back to active automatically.
        </p>
        <p className="muted">
          <strong>Remove fully</strong> - their login access to this agency is revoked entirely, in
          addition to clearing all their assignments.
        </p>
      </div>
    </Shell>
  );
}
