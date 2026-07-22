import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function ProjectsList() {
  const { session } = useAuth();
  const [projects, setProjects] = useState(null);
  const [clients, setClients] = useState([]);
  const [error, setError] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [name, setName] = useState("");
  const [clientId, setClientId] = useState("");
  const navigate = useNavigate();

  async function load() {
    try {
      const p = await api.listProjects(session.access_token);
      setProjects(p);
      if (session.role !== "client_user") {
        setClients(await api.listClients(session.access_token));
      }
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function createProject(e) {
    e.preventDefault();
    try {
      await api.createProject(session.access_token, { name, client_id: clientId });
      setShowNew(false);
      setName("");
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Shell>
      <div className="top-row">
        <h1>Projects</h1>
        {session.role !== "client_user" && (
          <button className="btn" onClick={() => setShowNew((s) => !s)}>+ New project</button>
        )}
      </div>

      {error && <div className="error-banner">{error}</div>}

      {showNew && (
        <form className="card" style={{ marginBottom: 20 }} onSubmit={createProject}>
          <div className="field">
            <label>Project name</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field">
            <label>Client</label>
            <select required value={clientId} onChange={(e) => setClientId(e.target.value)}>
              <option value="">Select a client</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <button className="btn">Create project</button>
        </form>
      )}

      {projects === null && <p className="muted">Loading...</p>}
      {projects?.length === 0 && (
        <p className="muted">
          {session.role === "client_user"
            ? "No projects have been shared with you yet."
            : "No projects yet. Create one to get started."}
        </p>
      )}

      <div style={{ display: "grid", gap: 12 }}>
        {projects?.map((p) => (
          <div key={p.id} className="card" style={{ cursor: "pointer" }} onClick={() => navigate(`/projects/${p.id}`)}>
            <div style={{ fontWeight: 600 }}>{p.name}</div>
            {p.description && <div className="muted" style={{ marginTop: 4 }}>{p.description}</div>}
          </div>
        ))}
      </div>
    </Shell>
  );
}
