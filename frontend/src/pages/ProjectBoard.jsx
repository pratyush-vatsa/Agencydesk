import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";
import TaskModal from "../components/TaskModal";

const STATUSES = ["todo", "in_progress", "in_review", "done"];
const STATUS_LABELS = { todo: "To do", in_progress: "In progress", in_review: "In review", done: "Done" };

export default function ProjectBoard() {
  const { projectId } = useParams();
  const { session } = useAuth();
  const [project, setProject] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [error, setError] = useState("");
  const [showNewTask, setShowNewTask] = useState(false);
  const [title, setTitle] = useState("");
  const [visibility, setVisibility] = useState("internal");
  const [activeTaskId, setActiveTaskId] = useState(null);

  async function load() {
    try {
      const [p, t, d] = await Promise.all([
        api.getProject(session.access_token, projectId),
        api.listTasks(session.access_token, projectId),
        api.projectDashboard(session.access_token, projectId),
      ]);
      setProject(p);
      setTasks(t);
      setDashboard(d);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => { load(); }, [projectId]);

  async function createTask(e) {
    e.preventDefault();
    try {
      await api.createTask(session.access_token, projectId, { title, visibility });
      setShowNewTask(false);
      setTitle("");
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!project) return <Shell>{error ? <div className="error-banner">{error}</div> : <p className="muted">Loading...</p>}</Shell>;

  return (
    <Shell>
      <div className="top-row">
        <div>
          <h1>{project.name}</h1>
          {project.description && <p className="muted">{project.description}</p>}
        </div>
        {session.role !== "client_user" && (
          <button className="btn" onClick={() => setShowNewTask((s) => !s)}>+ New task</button>
        )}
      </div>

      {error && <div className="error-banner">{error}</div>}

      {dashboard && (
        <div className="stat-row">
          {STATUSES.map((s) => (
            <div className="stat" key={s}>
              <div className="num">{dashboard.task_counts_by_status[s] || 0}</div>
              <div className="label">{STATUS_LABELS[s]}</div>
            </div>
          ))}
          <div className="stat">
            <div className="num">{dashboard.total_hours}</div>
            <div className="label">Hours logged</div>
          </div>
        </div>
      )}

      {showNewTask && (
        <form className="card" style={{ marginBottom: 20 }} onSubmit={createTask}>
          <div className="field">
            <label>Title</label>
            <input required value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field">
            <label>Visibility</label>
            <select value={visibility} onChange={(e) => setVisibility(e.target.value)}>
              <option value="internal">Internal (agency-only)</option>
              <option value="client_visible">Client-visible</option>
            </select>
          </div>
          <button className="btn">Create task</button>
        </form>
      )}

      <div className="board">
        {STATUSES.map((status) => (
          <div className="board-col" key={status}>
            <h4>{STATUS_LABELS[status]}</h4>
            {tasks.filter((t) => t.status === status).map((t) => (
              <div key={t.id} className={`task-card rail ${t.visibility}`} onClick={() => setActiveTaskId(t.id)}>
                <div className="title">{t.title}</div>
                <div className="meta">
                  <span className={`vis-tag ${t.visibility}`}>{t.visibility === "client_visible" ? "Client" : "Internal"}</span>
                  {t.priority && <span>{t.priority}</span>}
                </div>
              </div>
            ))}
            {tasks.filter((t) => t.status === status).length === 0 && <p className="muted" style={{ fontSize: 12 }}>Nothing here</p>}
          </div>
        ))}
      </div>

      {activeTaskId && (
        <TaskModal taskId={activeTaskId} onClose={() => { setActiveTaskId(null); load(); }} />
      )}
    </Shell>
  );
}
