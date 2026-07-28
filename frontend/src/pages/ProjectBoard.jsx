import { useEffect, useRef, useState } from "react";
import { useParams, useNavigate, useSearchParams, Link } from "react-router-dom";
import { Plus, Users, UserMinus, MessageSquare, MessagesSquare, Repeat, GitBranch, Trash2, ChevronDown, ChevronRight } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";
import TaskModal from "../components/TaskModal";
import ClientLogPanel from "../components/ClientLogPanel";
import ProjectAutomationsPanel from "../components/ProjectAutomationsPanel";
import DependencyFlowchart from "../components/DependencyFlowchart";

const STATUSES = ["todo", "in_progress", "in_review", "done"];
const STATUS_LABELS = { todo: "To do", in_progress: "In progress", in_review: "In review", done: "Done" };
const PRIORITY_ORDER = { urgent: 0, high: 1, medium: 2, low: 3 };

export default function ProjectBoard() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { session } = useAuth();
  const [project, setProject] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [allMembers, setAllMembers] = useState([]); // whole agency, for admin to assign to project
  const [projectTeam, setProjectTeam] = useState([]); // who's actually assigned to this project
  const [error, setError] = useState("");
  const [showNewTask, setShowNewTask] = useState(false);
  const newTaskFormRef = useRef(null);
  const [showTeam, setShowTeam] = useState(false);
  const [form, setForm] = useState({ title: "", visibility: "internal", priority: "medium", start_date: "", due_date: "", assignee_user_id: "" });
  const [activeTaskId, setActiveTaskId] = useState(null);

  useEffect(() => {
    const fromNotification = searchParams.get("task");
    if (fromNotification) setActiveTaskId(fromNotification);
  }, [searchParams]);
  const [showMessageClient, setShowMessageClient] = useState(false);
  const [showAutomations, setShowAutomations] = useState(false);
  const [myRecurringTaskOnThisProject, setMyRecurringTaskOnThisProject] = useState(null);
  const [expandedTaskIds, setExpandedTaskIds] = useState(new Set());
  const [showFlowchart, setShowFlowchart] = useState(false);
  const [editingDates, setEditingDates] = useState(false);
  const [dateForm, setDateForm] = useState({ start_date: "", due_date: "" });

  const isAdmin = session.role === "agency_admin";
  const isStaff = session.role !== "client_user";

  function memberName(userId) {
    const m = allMembers.find((m) => m.user_id === userId);
    return m ? m.name : null;
  }

  function subtasksOf(taskId) {
    return tasks.filter((t) => t.parent_task_id === taskId);
  }

  function toggleExpanded(taskId, e) {
    e.stopPropagation(); // don't also open the full task modal
    setExpandedTaskIds((prev) => {
      const next = new Set(prev);
      if (next.has(taskId)) next.delete(taskId); else next.add(taskId);
      return next;
    });
  }

  async function load(silent = false) {
    try {
      const calls = [
        api.getProject(session.access_token, projectId),
        api.listTasks(session.access_token, projectId),
        api.projectDashboard(session.access_token, projectId),
      ];
      if (isStaff) {
        calls.push(api.listTeamMembers(session.access_token));
        calls.push(api.listProjectTeam(session.access_token, projectId));
      }
      const results = await Promise.all(calls);
      setProject(results[0]);
      setTasks(results[1]);
      setDashboard(results[2]);
      if (isStaff) {
        setAllMembers(results[3]);
        setProjectTeam(results[4]);
      }
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 5000);
    return () => clearInterval(interval);
  }, [projectId]);

  useEffect(() => {
    if (session.role !== "agency_admin") return;
    api.listRecurringTasks(session.access_token).then((all) => {
      const mine = all.find((r) => r.project_id === projectId && r.assignee_user_id === session.user_id);
      setMyRecurringTaskOnThisProject(mine || null);
    }).catch(() => {});
  }, [projectId]);

  useEffect(() => {
    if (!showNewTask) return;
    function handleClickOutside(e) {
      if (newTaskFormRef.current && !newTaskFormRef.current.contains(e.target)) {
        setShowNewTask(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [showNewTask]);

  async function createTask(e) {
    e.preventDefault();
    try {
      await api.createTask(session.access_token, projectId, {
        title: form.title,
        visibility: form.visibility,
        priority: form.priority,
        start_date: form.start_date || null,
        due_date: form.due_date || null,
        assignee_user_id: form.assignee_user_id || null,
      });
      setShowNewTask(false);
      setForm({ title: "", visibility: "internal", priority: "medium", start_date: "", due_date: "", assignee_user_id: "" });
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function assign(userId) {
    try { await api.assignMember(session.access_token, projectId, userId); load(); }
    catch (err) { setError(err.message); }
  }

  async function unassign(userId) {
    try {
      const res = await api.unassignMember(session.access_token, projectId, userId);
      load();
    } catch (err) { setError(err.message); }
  }

  async function saveDates(e) {
    e.preventDefault();
    try {
      await api.updateProject(session.access_token, projectId, {
        start_date: dateForm.start_date || null, due_date: dateForm.due_date || null,
      });
      setEditingDates(false);
      load();
    } catch (err) { setError(err.message); }
  }

  function openDateEditor() {
    setDateForm({ start_date: project.start_date || "", due_date: project.due_date || "" });
    setEditingDates(true);
  }

  async function deleteThisProject() {
    if (!window.confirm(
      `Permanently delete "${project.name}"? Every task, comment, file, and time entry on it is deleted too, ` +
      `and everyone assigned will be unassigned and notified. This can't be undone.`
    )) return;
    try {
      await api.deleteProject(session.access_token, projectId);
      navigate("/");
    } catch (err) { setError(err.message); }
  }

  if (!project) return <Shell>{error ? <div className="error-banner">{error}</div> : <p className="muted"><span className="spinner"></span>Loading...</p>}</Shell>;

  const unassignedMembers = allMembers.filter(
    (m) => m.status === "active" && m.role === "agency_member" && !projectTeam.some((t) => t.user_id === m.user_id)
  );

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>{project.name}</h1>
          {project.description && <p className="muted" style={{ marginTop: 6 }}>{project.description}</p>}
          {(project.start_date || project.due_date) && (
            <p className="muted" style={{ marginTop: 6, fontSize: 12.5 }}>
              {project.start_date && `Starts ${project.start_date}`}
              {project.start_date && project.due_date && " · "}
              {project.due_date && `Expected due ${project.due_date}`}
              {isAdmin && (
                <button className="btn secondary" style={{ marginLeft: 10, padding: "2px 8px", fontSize: 11 }}
                        onClick={openDateEditor}>Edit dates</button>
              )}
            </p>
          )}
          {!project.start_date && !project.due_date && isAdmin && (
            <button className="btn secondary" style={{ marginTop: 8, fontSize: 12 }} onClick={openDateEditor}>
              Set start/due dates
            </button>
          )}
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, rowGap: 8 }}>
          {isStaff && <button className="btn secondary" onClick={() => setShowTeam((s) => !s)}><Users size={15} /> Team</button>}
          {isStaff && <button className="btn secondary" onClick={() => setShowMessageClient(true)}><MessageSquare size={15} /> Message client</button>}
          {isStaff && <button className="btn secondary" onClick={() => setShowFlowchart(true)}><GitBranch size={15} /> Flowchart</button>}
          {isStaff && <Link to={`/projects/${projectId}/chat`} className="btn secondary"><MessagesSquare size={15} /> Team chat</Link>}
          {isStaff && (
            <button className="btn secondary" onClick={() => setShowAutomations(true)}>
              <Repeat size={15} /> {isAdmin ? "Automations" : "Recurring Tasks"}
            </button>
          )}
          {isAdmin && myRecurringTaskOnThisProject && (
            <button className="btn secondary" onClick={() => setActiveTaskId(myRecurringTaskOnThisProject.current_task_id)}>
              <Repeat size={15} /> My recurring task: {myRecurringTaskOnThisProject.title}
            </button>
          )}
          {isStaff && <button className="btn" onClick={() => setShowNewTask(true)}><Plus size={15} /> New task</button>}
          {isAdmin && <button className="btn danger" onClick={deleteThisProject}><Trash2 size={15} /> Delete project</button>}
        </div>
      </div>

      {editingDates && (
        <form className="card" style={{ marginBottom: 20, maxWidth: 420 }} onSubmit={saveDates}>
          <div className="section-title" style={{ marginTop: 0 }}>Project dates</div>
          <p className="muted" style={{ fontSize: 12, marginBottom: 12 }}>
            Both dates are visible to the client. Changing the due date notifies everyone with access to this project.
          </p>
          <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="field">
              <label>Start date</label>
              <input type="date" value={dateForm.start_date} onChange={(e) => setDateForm({ ...dateForm, start_date: e.target.value })} />
            </div>
            <div className="field">
              <label>Expected due date</label>
              <input type="date" value={dateForm.due_date} onChange={(e) => setDateForm({ ...dateForm, due_date: e.target.value })} />
            </div>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn">Save</button>
            <button type="button" className="btn secondary" onClick={() => setEditingDates(false)}>Cancel</button>
          </div>
        </form>
      )}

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

      {showTeam && isStaff && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="section-title" style={{ marginTop: 0 }}>Working on this project</div>
          {projectTeam.length === 0 && <p className="muted">Nobody assigned yet - agency_members can't see this project until they are.</p>}
          {projectTeam.map((m) => (
            <div key={m.user_id} style={{ display: "flex", justifyContent: "space-between", padding: "8px 0" }}>
              <span>{m.name}</span>
              {isAdmin && <button className="btn secondary" onClick={() => unassign(m.user_id)}><UserMinus size={13} /> Unassign</button>}
            </div>
          ))}
          {isAdmin && unassignedMembers.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <label className="muted" style={{ fontSize: 12.5, fontWeight: 600 }}>Add a member</label>
              <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
                <select id="add-member-select" style={{ flex: 1, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }}>
                  {unassignedMembers.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
                </select>
                <button className="btn" onClick={() => assign(document.getElementById("add-member-select").value)}>Assign</button>
              </div>
            </div>
          )}
        </div>
      )}

      {showNewTask && (
        <form ref={newTaskFormRef} className="card" style={{ marginBottom: 20 }} onSubmit={createTask}>
          <div className="field">
            <label>Title</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </div>
          <div className="responsive-grid-3" style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
            <div className="field">
              <label>Priority</label>
              <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div className="field">
              <label>Start date</label>
              <input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            </div>
            <div className="field">
              <label>Due date</label>
              <input type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </div>
          </div>
          <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="field">
              <label>Visibility</label>
              <select value={form.visibility} onChange={(e) => setForm({ ...form, visibility: e.target.value })}>
                <option value="internal">Internal (agency-only)</option>
                <option value="client_visible">Client-visible</option>
              </select>
            </div>
            <div className="field">
              <label>Assignee</label>
              <select value={form.assignee_user_id} onChange={(e) => setForm({ ...form, assignee_user_id: e.target.value })}>
                <option value="">Unassigned</option>
                {allMembers.filter((m) => m.status === "active").map((m) => (
                  <option key={m.user_id} value={m.user_id}>{m.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn">Create task</button>
            <button type="button" className="btn secondary" onClick={() => setShowNewTask(false)}>Cancel</button>
          </div>
        </form>
      )}

      <div className="board">
        {STATUSES.map((status) => (
          <div className="board-col" key={status}>
            <h4>{STATUS_LABELS[status]}</h4>
            {tasks
              .filter((t) => t.status === status && !t.parent_task_id)
              .sort((a, b) => PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority])
              .map((t) => (
                <div key={t.id} className={`task-card rail ${t.visibility}`} onClick={() => setActiveTaskId(t.id)}>
                  <div className="title">{t.title}</div>
                  <div className="meta">
                    <span className={`vis-tag ${t.visibility}`}>{t.visibility === "client_visible" ? "Client" : "Internal"}</span>
                    <span className={`pill priority-${t.priority}`}>{t.priority}</span>
                  </div>
                  <div className="meta" style={{ marginTop: 6 }}>
                    <span>{t.assignee_user_id ? (memberName(t.assignee_user_id) || "Assigned") : "Unassigned"}</span>
                    {t.due_date && <span>Due {t.due_date}</span>}
                  </div>
                  {t.start_date && <div className="muted" style={{ fontSize: 11, marginTop: 2 }}>Starts {t.start_date}</div>}
                  {subtasksOf(t.id).length > 0 && (
                    <>
                      <button className="btn secondary" style={{ padding: "2px 8px", marginTop: 8, fontSize: 11 }}
                              onClick={(e) => toggleExpanded(t.id, e)}>
                        {expandedTaskIds.has(t.id) ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                        {" "}{subtasksOf(t.id).length} subtask{subtasksOf(t.id).length === 1 ? "" : "s"}
                      </button>
                      {expandedTaskIds.has(t.id) && (
                        <div style={{ marginTop: 6, marginLeft: 4, borderLeft: "2px solid var(--line)", paddingLeft: 10 }}
                             onClick={(e) => e.stopPropagation()}>
                          {subtasksOf(t.id).map((s) => (
                            <div key={s.id} onClick={() => setActiveTaskId(s.id)}
                                 style={{ display: "flex", justifyContent: "space-between", alignItems: "center",
                                          fontSize: 11.5, marginBottom: 4, cursor: "pointer" }}>
                              <span>{s.title}</span>
                              <span className={`pill status-${s.status}`} style={{ fontSize: 9 }}>{s.status.replace("_", " ")}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))}
            {tasks.filter((t) => t.status === status && !t.parent_task_id).length === 0 && <p className="muted" style={{ fontSize: 12 }}>Nothing here</p>}
          </div>
        ))}
      </div>

      {activeTaskId && (
        <TaskModal taskId={activeTaskId} members={allMembers} projectTasks={tasks} onClose={() => { setActiveTaskId(null); load(); }} />
      )}
      {showMessageClient && (
        <ClientLogPanel
          client={{ id: project.client_id, name: project.client_name }}
          initialProjectId={projectId}
          onClose={() => setShowMessageClient(false)}
        />
      )}
      {showAutomations && (
        <ProjectAutomationsPanel projectId={projectId} members={projectTeam} onClose={() => setShowAutomations(false)} />
      )}
      {showFlowchart && (
        <DependencyFlowchart projectId={projectId} onClose={() => setShowFlowchart(false)} />
      )}
    </Shell>
  );
}
