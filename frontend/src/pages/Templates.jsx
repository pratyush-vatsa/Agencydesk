import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Trash2, X, GitBranch, ArrowUpRight } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const emptyTask = {
  title: "", visibility: "internal", priority: "medium",
  relative_start_days: "", relative_due_days: "", depends_on_indices: [],
};

export default function Templates() {
  const { session } = useAuth();
  const navigate = useNavigate();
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

  function toggleDependency(taskIndex, depIndex) {
    const next = [...tasks];
    const current = next[taskIndex].depends_on_indices;
    next[taskIndex] = {
      ...next[taskIndex],
      depends_on_indices: current.includes(depIndex)
        ? current.filter((d) => d !== depIndex)
        : [...current, depIndex],
    };
    setTasks(next);
  }

  function removeTaskRow(i) {
    const next = tasks
      .filter((_, idx) => idx !== i)
      .map((t) => ({
        ...t,
        depends_on_indices: t.depends_on_indices
          .filter((d) => d !== i)
          .map((d) => (d > i ? d - 1 : d)),
      }));
    setTasks(next);
  }

  async function createTemplate(e) {
    e.preventDefault();
    try {
      await api.createTemplate(session.access_token, {
        name, description,
        tasks: tasks.filter((t) => t.title.trim()).map((t, i) => ({
          title: t.title, visibility: t.visibility, priority: t.priority, sort_order: i,
          relative_start_days: t.relative_start_days === "" ? null : Number(t.relative_start_days),
          relative_due_days: t.relative_due_days === "" ? null : Number(t.relative_due_days),
          depends_on_indices: t.depends_on_indices,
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
            Spin up a project with its usual tasks already created - already scoped internal/client-visible,
            with dependencies and dates already mapped out.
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
          <p className="muted" style={{ fontSize: 11.5, marginBottom: 10 }}>
            Start/due are days after the project's own start date. A task can depend on any earlier
            row - it won't be allowed to start (once instantiated) until that task's due date passes.
          </p>
          {tasks.map((t, i) => (
            <div key={i} className="card" style={{ marginBottom: 10, background: "var(--slate-wash)" }}>
              <div className="responsive-grid-6col" style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 90px 90px 32px", gap: 8, alignItems: "center", marginBottom: i > 0 ? 8 : 0 }}>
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
                <input type="number" min="0" placeholder="start +d" value={t.relative_start_days}
                       onChange={(e) => updateTask(i, "relative_start_days", e.target.value)} />
                <input type="number" min="0" placeholder="due +d" value={t.relative_due_days}
                       onChange={(e) => updateTask(i, "relative_due_days", e.target.value)} />
                <button type="button" className="btn secondary" style={{ padding: "6px 8px" }}
                        onClick={() => removeTaskRow(i)}><X size={13} /></button>
              </div>
              {i > 0 && (
                <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", fontSize: 11.5 }}>
                  <span className="muted" style={{ display: "flex", alignItems: "center", gap: 4 }}>
                    <GitBranch size={11} /> Depends on:
                  </span>
                  {tasks.slice(0, i).map((other, otherIndex) => (
                    <label key={otherIndex} style={{ display: "flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
                      <input type="checkbox" checked={t.depends_on_indices.includes(otherIndex)}
                             onChange={() => toggleDependency(i, otherIndex)} />
                      {other.title || `Task ${otherIndex + 1}`}
                    </label>
                  ))}
                  {tasks.slice(0, i).length === 0 && <span className="muted">no earlier tasks</span>}
                </div>
              )}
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
        {templates?.map((t, i) => (
          <div key={t.id} className={`card template-card tint-${i % 3}`}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <div style={{ cursor: "pointer", flex: 1 }} onClick={() => navigate(`/?template=${t.id}`)}>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ fontWeight: 700, fontSize: 14.5 }}>{t.name}</span>
                  {t.is_default && <span className="pill">Built-in</span>}
                  <ArrowUpRight size={15} className="template-card-arrow" />
                </div>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 4 }}>{t.task_count} tasks{t.description ? ` · ${t.description}` : ""} · click to start a project from this</p>
              </div>
              {!t.is_default && (
                <button className="btn secondary" onClick={() => remove(t.id)}><Trash2 size={13} /></button>
              )}
            </div>
            {detailId === t.id && detail && (
              <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
                {detail.tasks.map((dt) => {
                  const blockerTitles = dt.depends_on_template_task_ids
                    .map((id) => detail.tasks.find((x) => x.id === id)?.title)
                    .filter(Boolean);
                  return (
                    <div key={dt.id} style={{ marginBottom: 8 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                        <span>{dt.title}</span>
                        <span className="muted">
                          {dt.visibility === "client_visible" ? "Client-visible" : "Internal"}
                          {dt.relative_start_days != null && ` · starts +${dt.relative_start_days}d`}
                          {dt.relative_due_days != null && ` · due +${dt.relative_due_days}d`}
                        </span>
                      </div>
                      {blockerTitles.length > 0 && (
                        <div className="muted" style={{ fontSize: 11, marginTop: 2 }}>
                          <GitBranch size={10} style={{ verticalAlign: -1 }} /> depends on: {blockerTitles.join(", ")}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        ))}
        {templates?.length === 0 && <p className="muted">No templates yet - create one above.</p>}
      </div>
    </Shell>
  );
}
