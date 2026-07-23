import { useEffect, useState } from "react";
import { Send } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const TYPE_LABELS = {
  form_sent: "Form sent",
  form_submitted: "Form submitted",
  project_request_accepted: "Project request accepted",
  project_request_rejected: "Project request rejected",
};

export default function ClientLogPanel({ client, initialProjectId = "", onClose }) {
  const { session } = useAuth();
  const [log, setLog] = useState(null);
  const [projects, setProjects] = useState([]);
  const [projectId, setProjectId] = useState(initialProjectId || "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isClientViewer = session.role === "client_user";

  async function loadProjects() {
    try {
      if (isClientViewer) {
        setProjects(await api.listProjects(session.access_token));
      } else {
        const d = await api.getClientDetail(session.access_token, client.id);
        setProjects(d.projects);
      }
    } catch { /* non-critical */ }
  }

  async function loadLog(silent = false) {
    try {
      setLog(await api.getClientLog(session.access_token, client.id, projectId || null));
    } catch (err) { if (!silent) setError(err.message); }
  }

  useEffect(() => { loadProjects(); }, [client.id]);
  useEffect(() => {
    loadLog();
    const interval = setInterval(() => loadLog(true), 5000);
    return () => clearInterval(interval);
  }, [client.id, projectId]);

  async function send(e) {
    e.preventDefault();
    if (!message.trim()) return;
    setBusy(true);
    try {
      await api.postClientLogMessage(session.access_token, client.id, message, projectId || null);
      setMessage("");
      loadLog();
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: 560, display: "flex", flexDirection: "column", maxHeight: "80vh" }}
           onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>{client.name}</h2>
          <button className="btn secondary" onClick={onClose}>Close</button>
        </div>

        {projects.length > 0 && (
          <div className="field" style={{ marginBottom: 8 }}>
            <label>Conversation</label>
            <select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
              <option value="">General (not tied to a specific project)</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
        )}
        <p className="muted" style={{ marginBottom: 16 }}>
          {projectId
            ? "This thread is scoped to this project - it won't mix with conversations about other projects."
            : "General conversation - not tied to any one project. Pick a project above to keep that discussion separate."}
        </p>
        {error && <div className="error-banner">{error}</div>}

        <div className="chat-thread" style={{ flex: 1, marginBottom: 16, maxHeight: "none" }}>
          {log === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
          {log?.length === 0 && <p className="muted">No activity yet in this thread.</p>}
          {log?.map((entry) => (
            entry.type === "message" ? (
              <div key={entry.id} className={`chat-row side-${entry.author_is_client ? (isClientViewer ? "right" : "left") : (isClientViewer ? "left" : "right")}`}>
                <div className="chat-bubble">
                  <div className="chat-author">{entry.author_name}</div>
                  {entry.body}
                  <div className="chat-time">{new Date(entry.created_at).toLocaleString()}</div>
                </div>
              </div>
            ) : (
              <div key={entry.id} className="chat-bubble system">{TYPE_LABELS[entry.type] || entry.type}: {entry.body}</div>
            )
          ))}
        </div>

        <form onSubmit={send} style={{ display: "flex", gap: 8 }}>
          <input
            value={message} onChange={(e) => setMessage(e.target.value)}
            placeholder="Send a message..."
            style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }}
          />
          <button className="btn" disabled={busy}><Send size={14} /></button>
        </form>
      </div>
    </div>
  );
}
