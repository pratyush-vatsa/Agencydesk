import { useEffect, useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const emptyTask = { title: "", visibility: "internal", priority: "medium", relative_due_days: "" };

export default function Templates() {
  const { session } = useAuth();
  const [templates, setTemplates] = useState(null);
  const [error, setError] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [tasks, setTasks] = useState([{ ...emptyTask }]);
  const [detailId, setDetailId] = useState(null);
  const [detail, setDetail] = useState(null);

  async function load() {
    try {
      setTemplates(await api.listTemplates(session.access_token));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

  function updateTask(i, field, value) {
    const next = [...tasks];
    next[i] = { ...next[i], [field]: value };
    setTasks(next);
  }

  async function createTemplate(e) {
    e.preventDefault();
    try {
      await api.createTemplate(session.access_token, {
        name, description,
        tasks: tasks.filter((t) => t.title.trim()).map((t, i) => ({
          ...t, sort_order: i,
          relative_due_days: t.relative_due_days === "" ? null : Number(t.relative_due_days),
        })),
      });
      setShowNew(false); setName(""); setDescription(""); setTasks([{ ...emptyTask }]);
      load();
    } catch (err) { setError(err.message); }
  }

  async function openDetail(id) {
    setDetailId(id);
    setDetail(await api.getTemplate(session.access_token, id));
  }

  async function remove(id) {
    try {
      await api.deleteTemplate(session.access_token, id);
      setDetailId(null);
      load();
    } catch (err) { setError(err.message); }
  }

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Project templates</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            Spin up a project with its usual tasks already created - already scoped internal/client-visible.
          </p>
        </div>
        <button className="btn" onClick={() => setShowNew((s) => !s)}><Plus size={15} /> New template</button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {showNew && (
        <form className="card" style={{ marginBottom: 24 }} onSubmit={createTemplate}>
          <div className="field">
            <label>Template name</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Website Redesign" autoFocus />
          </div>
          <div className="field">
            <label>Description (optional)</label>
            <input value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>

          <div className="section-title" style={{ marginTop: 8 }}>Tasks</div>
          {tasks.map((t, i) => (
            <div key={i} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 90px 32px", gap: 8, marginBottom: 8, alignItems: "center" }}>
              <input placeholder="Task title" value={t.title} onChange={(e) => updateTask(i, "title", e.target.value)} />
              <select value={t.visibility} onChange={(e) => updateTask(i, "visibility", e.target.value)}>
                <option value="internal">Internal</option>
                <option value="client_visible">Client-visible</option>
              </select>
              <select value={t.priority} onChange={(e) => updateTask(i, "priority", e.target.value)}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
              <input type="number" min="0" placeholder="due +days" value={t.relative_due_days}
                     onChange={(e) => updateTask(i, "relative_due_days", e.target.value)} />
              <button type="button" className="btn secondary" style={{ padding: "6px 8px" }}
                      onClick={() => setTasks(tasks.filter((_, idx) => idx !== i))}><X size={13} /></button>
            </div>
          ))}
          <button type="button" className="btn secondary" style={{ marginBottom: 16 }}
                  onClick={() => setTasks([...tasks, { ...emptyTask }])}><Plus size={13} /> Add task row</button>
          <div>
            <button className="btn">Save template</button>
          </div>
        </form>
      )}

      {templates === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
      <div style={{ display: "grid", gap: 12 }}>
        {templates?.map((t) => (
          <div key={t.id} className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ cursor: "pointer" }} onClick={() => openDetail(t.id)}>
                <div style={{ fontWeight: 600, textDecoration: "underline" }}>{t.name}</div>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>{t.task_count} tasks{t.description ? ` · ${t.description}` : ""}</p>
              </div>
              <button className="btn secondary" onClick={() => remove(t.id)}><Trash2 size={13} /></button>
            </div>
            {detailId === t.id && detail && (
              <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
                {detail.tasks.map((dt) => (
                  <div key={dt.id} style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginBottom: 4 }}>
                    <span>{dt.title}</span>
                    <span className="muted">
                      {dt.visibility === "client_visible" ? "Client-visible" : "Internal"}
                      {dt.relative_due_days != null && ` · due +${dt.relative_due_days}d`}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        {templates?.length === 0 && <p className="muted">No templates yet - create one above.</p>}
      </div>
    </Shell>
  );
}
