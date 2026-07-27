import { useEffect, useState } from "react";
import { Send, ClipboardList, Check, X, Plus, Trash2, Paperclip, Download } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const FIELD_TYPES = [
  { value: "text", label: "Short text" },
  { value: "textarea", label: "Long text" },
  { value: "select", label: "Multiple choice" },
];

export default function IntakeForms() {
  const { session } = useAuth();
  const [tab, setTab] = useState("send"); // send | requests | builder
  const [forms, setForms] = useState([]);
  const [clients, setClients] = useState([]);
  const [projectRequests, setProjectRequests] = useState(null);
  const [attachments, setAttachments] = useState({}); // submission_id -> [{id, filename}]
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [sendClientId, setSendClientId] = useState("");
  const [sendFormId, setSendFormId] = useState("");

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [fields, setFields] = useState([{ id: "q1", label: "", type: "text", options: "" }]);

  async function load() {
    try {
      setForms(await api.listIntakeForms(session.access_token));
      setClients(await api.listClients(session.access_token));
      setProjectRequests(await api.listProjectRequests(session.access_token));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

  useEffect(() => {
    if (tab === "requests" && projectRequests) {
      projectRequests.forEach((r) => loadAttachments(r.submission_id));
    }
  }, [tab, projectRequests]);

  async function sendForm(e) {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await api.sendFormToClient(session.access_token, sendClientId, sendFormId);
      const client = clients.find((c) => c.id === sendClientId);
      setNotice(`Form sent to ${client?.name} - they'll see it in their portal.`);
      setSendClientId(""); setSendFormId("");
    } catch (err) { setError(err.message); }
  }

  function addField() {
    setFields((f) => [...f, { id: `q${f.length + 1}`, label: "", type: "text", options: "" }]);
  }
  function updateField(i, patch) {
    setFields((f) => f.map((field, idx) => (idx === i ? { ...field, ...patch } : field)));
  }
  function removeField(i) {
    setFields((f) => f.filter((_, idx) => idx !== i));
  }

  async function createForm(e) {
    e.preventDefault();
    setError("");
    try {
      await api.createIntakeForm(session.access_token, {
        title, description: description || null,
        fields: fields.map((f) => ({
          id: f.id, label: f.label, type: f.type,
          options: f.type === "select" ? f.options.split(",").map((o) => o.trim()).filter(Boolean) : null,
        })),
      });
      setTitle(""); setDescription("");
      setFields([{ id: "q1", label: "", type: "text", options: "" }]);
      setNotice("Custom form created - you can now send it to any client.");
      setTab("send");
      load();
    } catch (err) { setError(err.message); }
  }

  async function review(id, accept) {
    setError("");
    try {
      if (accept) await api.acceptProjectRequest(session.access_token, id);
      else await api.rejectProjectRequest(session.access_token, id);
      load();
    } catch (err) { setError(err.message); }
  }

  async function loadAttachments(submissionId) {
    if (attachments[submissionId]) return; // already loaded
    try {
      const files = await api.listSubmissionFiles(session.access_token, submissionId);
      setAttachments((prev) => ({ ...prev, [submissionId]: files }));
    } catch (err) { setError(err.message); }
  }

  async function download(fileId, filename) {
    try { await api.downloadSubmissionFile(session.access_token, fileId, filename); }
    catch (err) { setError(err.message); }
  }

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Intake & project requests</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            Send a form to a client, then review what comes back before it becomes a real project.
          </p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      <div style={{ display: "flex", gap: 8, marginBottom: 24 }}>
        <button className={`btn ${tab === "send" ? "" : "secondary"}`} onClick={() => setTab("send")}>Send a form</button>
        <button className={`btn ${tab === "requests" ? "" : "secondary"}`} onClick={() => setTab("requests")}>
          Project requests {projectRequests && `(${projectRequests.filter((r) => r.status === "pending").length})`}
        </button>
        <button className={`btn ${tab === "builder" ? "" : "secondary"}`} onClick={() => setTab("builder")}>Build custom form</button>
      </div>

      {tab === "send" && (
        <form className="card" style={{ maxWidth: 480 }} onSubmit={sendForm}>
          <div className="field">
            <label>Client</label>
            <select required value={sendClientId} onChange={(e) => setSendClientId(e.target.value)}>
              <option value="">Select a client</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label>Form</label>
            <select required value={sendFormId} onChange={(e) => setSendFormId(e.target.value)}>
              <option value="">Select a form</option>
              {forms.map((f) => (
                <option key={f.id} value={f.id}>{f.title}{f.kind === "project_request" ? " (default)" : ""}</option>
              ))}
            </select>
          </div>
          <button className="btn"><Send size={14} /> Send to client</button>
        </form>
      )}

      {tab === "builder" && (
        <form className="card" onSubmit={createForm}>
          <div className="field">
            <label>Form title</label>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Website feedback survey" />
          </div>
          <div className="field">
            <label>Description (optional)</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="section-title" style={{ marginTop: 20 }}>Questions</div>
          {fields.map((f, i) => (
            <div key={i} className="card" style={{ marginBottom: 10, background: "var(--paper)" }}>
              <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                <div style={{ flex: 1 }}>
                  <div className="field" style={{ marginBottom: 8 }}>
                    <input placeholder="Question label" required value={f.label}
                      onChange={(e) => updateField(i, { label: e.target.value })} />
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                    <select value={f.type} onChange={(e) => updateField(i, { type: e.target.value })}>
                      {FIELD_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                    </select>
                    {f.type === "select" && (
                      <input placeholder="Options, comma separated" value={f.options}
                        onChange={(e) => updateField(i, { options: e.target.value })}
                        style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }} />
                    )}
                  </div>
                </div>
                {fields.length > 1 && (
                  <button type="button" className="btn secondary" onClick={() => removeField(i)}><Trash2 size={13} /></button>
                )}
              </div>
            </div>
          ))}
          <button type="button" className="btn secondary" onClick={addField} style={{ marginBottom: 16 }}>
            <Plus size={13} /> Add question
          </button>
          <div><button className="btn">Create form</button></div>
        </form>
      )}

      {tab === "requests" && (
        <div style={{ display: "grid", gap: 12 }}>
          {projectRequests?.length === 0 && <p className="muted">No project requests yet.</p>}
          {projectRequests?.map((r) => (
            <div key={r.id} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <ClipboardList size={16} />
                    <span style={{ fontWeight: 600 }}>{r.project_name}</span>
                    <span className={`pill ${r.status === "pending" ? "" : r.status === "accepted" ? "status-done" : "approval-needs_changes"}`}>
                      {r.status}
                    </span>
                  </div>
                  <p className="muted" style={{ marginTop: 6 }}>from {r.client_name}</p>
                  <div style={{ marginTop: 10, fontSize: 13, display: "grid", gap: 4 }}>
                    {r.business_name && <div><span className="muted">Business: </span>{r.business_name}</div>}
                    {r.requirements && <div><span className="muted">Requirements: </span>{r.requirements}</div>}
                    {r.deadline && <div><span className="muted">Deadline: </span>{r.deadline}</div>}
                    {r.budget && <div><span className="muted">Budget: </span>{r.budget}</div>}
                  </div>
                  {attachments[r.submission_id]?.length > 0 && (
                    <div style={{ marginTop: 10 }}>
                      <span className="muted" style={{ fontSize: 12 }}>Brand assets: </span>
                      {attachments[r.submission_id].map((file) => (
                        <button key={file.id} className="btn secondary" style={{ marginRight: 6, marginTop: 4 }}
                                onClick={() => download(file.id, file.filename)}>
                          <Download size={12} /> {file.filename}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                {r.status === "pending" && (
                  <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
                    <button className="btn" onClick={() => review(r.id, true)}><Check size={13} /> Accept</button>
                    <button className="btn secondary" onClick={() => review(r.id, false)}><X size={13} /> Reject</button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Shell>
  );
}
