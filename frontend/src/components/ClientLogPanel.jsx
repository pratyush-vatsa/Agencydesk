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

export default function ClientLogPanel({ client, onClose }) {
  const { session } = useAuth();
  const [log, setLog] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setLog(await api.getClientLog(session.access_token, client.id));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, [client.id]);

  async function send(e) {
    e.preventDefault();
    if (!message.trim()) return;
    setBusy(true);
    try {
      await api.postClientLogMessage(session.access_token, client.id, message);
      setMessage("");
      load();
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
        <p className="muted" style={{ marginBottom: 16 }}>
          Every form sent, form submitted, and message with this client, in order - a structured log, not just a comment thread.
        </p>
        {error && <div className="error-banner">{error}</div>}

        <div style={{ flex: 1, overflowY: "auto", marginBottom: 16, paddingRight: 4 }}>
          {log === null && <p className="muted">Loading...</p>}
          {log?.length === 0 && <p className="muted">No activity yet.</p>}
          {log?.map((entry) => (
            entry.type === "message" ? (
              <div key={entry.id} className={`comment ${entry.author_is_client ? "client_visible" : "internal"}`}>
                <div className="author">{entry.author_name}</div>
                <div className="body">{entry.body}</div>
              </div>
            ) : (
              <div key={entry.id} className="comment system">
                <div className="body">{TYPE_LABELS[entry.type] || entry.type}: {entry.body}</div>
              </div>
            )
          ))}
        </div>

        <form onSubmit={send} style={{ display: "flex", gap: 8 }}>
          <input
            value={message} onChange={(e) => setMessage(e.target.value)}
            placeholder="Send a message to this client..."
            style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }}
          />
          <button className="btn" disabled={busy}><Send size={14} /></button>
        </form>
      </div>
    </div>
  );
}
