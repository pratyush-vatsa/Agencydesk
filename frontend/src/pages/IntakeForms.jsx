import { useEffect, useState } from "react";
import { Plus, Trash2, ClipboardList, Link2 } from "lucide-react";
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
  const [forms, setForms] = useState(null);
  const [clients, setClients] = useState([]);
  const [error, setError] = useState("");
  const [showBuilder, setShowBuilder] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [clientId, setClientId] = useState("");
  const [fields, setFields] = useState([{ id: "q1", label: "", type: "text", options: "" }]);
  const [createdLink, setCreatedLink] = useState(null);
  const [openSubmissionsFor, setOpenSubmissionsFor] = useState(null);
  const [submissions, setSubmissions] = useState([]);

  async function load() {
    try {
      setForms(await api.listIntakeForms(session.access_token));
      setClients(await api.listClients(session.access_token));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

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
      const payload = {
        title, description: description || null, client_id: clientId || null,
        fields: fields.map((f) => ({
          id: f.id, label: f.label, type: f.type,
          options: f.type === "select" ? f.options.split(",").map((o) => o.trim()).filter(Boolean) : null,
        })),
      };
      const created = await api.createIntakeForm(session.access_token, payload);
      setCreatedLink(`${window.location.origin}/intake/${created.public_token}`);
      setTitle(""); setDescription(""); setClientId("");
      setFields([{ id: "q1", label: "", type: "text", options: "" }]);
      setShowBuilder(false);
      load();
    } catch (err) { setError(err.message); }
  }

  async function viewSubmissions(formId) {
    if (openSubmissionsFor === formId) { setOpenSubmissionsFor(null); return; }
    try {
      setSubmissions(await api.listIntakeSubmissions(session.access_token, formId));
      setOpenSubmissionsFor(formId);
    } catch (err) { setError(err.message); }
  }

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Intake forms</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            Build a form once, share the link - whoever fills it out doesn't need an account.
          </p>
        </div>
        <button className="btn" onClick={() => { setShowBuilder((s) => !s); setCreatedLink(null); }}>
          <Plus size={15} /> New form
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {createdLink && (
        <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>
          <div style={{ fontWeight: 600, marginBottom: 6 }}>Form created</div>
          <div className="muted" style={{ marginBottom: 8 }}>Share this link with anyone - no account needed to fill it out:</div>
          <code style={{ background: "var(--slate-wash)", padding: "6px 10px", borderRadius: 6, display: "inline-block", wordBreak: "break-all" }}>
            {createdLink}
          </code>
        </div>
      )}

      {showBuilder && (
        <form className="card" style={{ marginBottom: 24 }} onSubmit={createForm}>
          <div className="field">
            <label>Form title</label>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="New client intake" />
          </div>
          <div className="field">
            <label>Description (optional)</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="field">
            <label>Link to an existing client (optional)</label>
            <select value={clientId} onChange={(e) => setClientId(e.target.value)}>
              <option value="">Not linked yet (new prospect)</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>

          <div className="section-title" style={{ marginTop: 20 }}>Questions</div>
          {fields.map((f, i) => (
            <div key={i} className="card" style={{ marginBottom: 10, background: "var(--paper)" }}>
              <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                <div style={{ flex: 1 }}>
                  <div className="field" style={{ marginBottom: 8 }}>
                    <input placeholder="Question label, e.g. What's your monthly budget?" required
                      value={f.label} onChange={(e) => updateField(i, { label: e.target.value })} />
                  </div>
                  <div style={{ display: "flex", gap: 10 }}>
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

      {forms === null && <p className="muted">Loading...</p>}
      {forms?.length === 0 && <p className="muted">No intake forms yet.</p>}

      <div style={{ display: "grid", gap: 12 }}>
        {forms?.map((f) => (
          <div key={f.id} className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <ClipboardList size={16} />
                  <span style={{ fontWeight: 600 }}>{f.title}</span>
                  {!f.is_active && <span className="vis-tag internal">Inactive</span>}
                </div>
                {f.description && <p className="muted" style={{ marginTop: 6 }}>{f.description}</p>}
                <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 8 }}>
                  <Link2 size={13} className="muted" />
                  <code style={{ fontSize: 11.5, background: "var(--slate-wash)", padding: "3px 7px", borderRadius: 5 }}>
                    /intake/{f.public_token}
                  </code>
                </div>
              </div>
              <button className="btn secondary" onClick={() => viewSubmissions(f.id)}>
                {f.submission_count} response{f.submission_count === 1 ? "" : "s"}
              </button>
            </div>

            {openSubmissionsFor === f.id && (
              <div style={{ marginTop: 16, borderTop: "1px solid var(--line)", paddingTop: 16 }}>
                {submissions.length === 0 && <p className="muted">No responses yet.</p>}
                {submissions.map((s) => (
                  <div key={s.id} style={{ marginBottom: 14, paddingBottom: 14, borderBottom: "1px solid var(--line)" }}>
                    <div style={{ fontWeight: 600, fontSize: 13 }}>{s.submitter_name} <span className="muted" style={{ fontWeight: 400 }}>· {s.submitter_email}</span></div>
                    {f.fields.map((field) => (
                      <div key={field.id} style={{ marginTop: 6, fontSize: 13 }}>
                        <span className="muted">{field.label}: </span>{s.answers[field.id] || "—"}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </Shell>
  );
}
