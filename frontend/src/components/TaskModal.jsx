import { useEffect, useRef, useState } from "react";
import { Download, Paperclip, Clock, Send, X, Pencil, Check } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const STATUSES = ["todo", "in_progress", "in_review", "done"];

export default function TaskModal({ taskId, members = [], onClose }) {
  const { session } = useAuth();
  const [task, setTask] = useState(null);
  const [comments, setComments] = useState([]);
  const [files, setFiles] = useState([]);
  const [timeEntries, setTimeEntries] = useState([]);
  const [error, setError] = useState("");

  const [newComment, setNewComment] = useState("");
  const [commentVisibility, setCommentVisibility] = useState("client_visible");
  const [fileVisibility, setFileVisibility] = useState("internal");
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const [timeMinutes, setTimeMinutes] = useState("");
  const [timeNote, setTimeNote] = useState("");
  const [editingEntry, setEditingEntry] = useState(null);

  const canWriteFully = session.role !== "client_user";
  const isClientViewer = session.role === "client_user";

  function memberName(userId) {
    const m = members.find((m) => m.user_id === userId);
    return m ? m.name : "Unknown";
  }

  async function load(silent = false) {
    try {
      const [t, c, f] = await Promise.all([
        api.getTask(session.access_token, taskId),
        api.listComments(session.access_token, taskId),
        api.listFiles(session.access_token, taskId),
      ]);
      setTask(t);
      setComments(c);
      setFiles(f);
      if (canWriteFully) {
        setTimeEntries(await api.listTimeEntries(session.access_token, taskId));
      }
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 4000);
    return () => clearInterval(interval);
  }, [taskId]);

  async function changeStatus(status) {
    try { await api.updateTask(session.access_token, taskId, { status }); load(); }
    catch (err) { setError(err.message); }
  }

  async function updateField(field, value) {
    try { await api.updateTask(session.access_token, taskId, { [field]: value || null }); load(); }
    catch (err) { setError(err.message); }
  }

  async function submitComment(e) {
    e.preventDefault();
    try {
      await api.createComment(session.access_token, taskId, {
        body: newComment,
        visibility: canWriteFully ? commentVisibility : "client_visible",
      });
      setNewComment("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function submitFile(e) {
    e.preventDefault();
    const file = fileInputRef.current?.files?.[0];
    if (!file) { setError("Choose a file first"); return; }
    setUploading(true);
    setError("");
    try {
      await api.uploadFile(session.access_token, taskId, file, fileVisibility);
      fileInputRef.current.value = "";
      load();
    } catch (err) { setError(err.message); }
    finally { setUploading(false); }
  }

  async function download(f) {
    try { await api.downloadFile(session.access_token, f.id, f.filename); }
    catch (err) { setError(err.message); }
  }

  async function setApproval(fileId, status) {
    try { await api.setFileApproval(session.access_token, fileId, status); load(); }
    catch (err) { setError(err.message); }
  }

  async function submitTime(e) {
    e.preventDefault();
    try {
      await api.logTime(session.access_token, taskId, { duration_minutes: Number(timeMinutes), note: timeNote });
      setTimeMinutes(""); setTimeNote("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function saveEditedEntry() {
    try {
      await api.updateTimeEntry(session.access_token, editingEntry.id, {
        duration_minutes: Number(editingEntry.duration_minutes), note: editingEntry.note,
      });
      setEditingEntry(null);
      load();
    } catch (err) { setError(err.message); }
  }

  function sideFor(authorIsClient) {
    if (isClientViewer) return authorIsClient ? "right" : "left";
    return authorIsClient ? "left" : "right";
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        {!task && <p className="muted"><span className="spinner"></span>Loading...</p>}
        {error && <div className="error-banner">{error}</div>}

        {task && (
          <>
            <div className="top-row" style={{ marginBottom: 8 }}>
              <h2>{task.title}</h2>
              <button className="btn secondary" onClick={onClose}><X size={14} /> Close</button>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <span className={`vis-tag ${task.visibility}`}>{task.visibility === "client_visible" ? "Client-visible" : "Internal"}</span>
              <span className={`pill priority-${task.priority}`}>{task.priority}</span>
              {task.due_date && <span className="pill">Due {task.due_date}</span>}
              <span className="pill">{task.assignee_user_id ? memberName(task.assignee_user_id) : "Unassigned"}</span>
            </div>

            <div className="section-title">Status</div>
            {canWriteFully ? (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {STATUSES.map((s) => (
                  <button key={s} className={`btn ${task.status === s ? "" : "secondary"}`} onClick={() => changeStatus(s)}>
                    {s.replace("_", " ")}
                  </button>
                ))}
              </div>
            ) : (
              <span className={`pill status-${task.status}`}>{task.status.replace("_", " ")}</span>
            )}

            {canWriteFully && (
              <>
                <div className="section-title">Details</div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <div className="field">
                    <label>Priority</label>
                    <select value={task.priority} onChange={(e) => updateField("priority", e.target.value)}>
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="urgent">Urgent</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Due date</label>
                    <input type="date" value={task.due_date || ""} onChange={(e) => updateField("due_date", e.target.value)} />
                  </div>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <div className="field">
                    <label>Assignee</label>
                    <select value={task.assignee_user_id || ""} onChange={(e) => updateField("assignee_user_id", e.target.value)}>
                      <option value="">Unassigned</option>
                      {members.filter((m) => m.status === "active" || m.status === "standby").map((m) => (
                        <option key={m.user_id} value={m.user_id}>{m.name}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label>Visibility</label>
                    <select value={task.visibility} onChange={(e) => updateField("visibility", e.target.value)}>
                      <option value="internal">Internal (agency-only)</option>
                      <option value="client_visible">Client-visible</option>
                    </select>
                    <div className="field-hint">
                      Switching to client-visible reveals this task (and any client-visible
                      comments/files already on it) to the client immediately.
                    </div>
                  </div>
                </div>
              </>
            )}

            <div className="section-title">Files</div>
            {files.map((f) => (
              <div key={f.id} className={`file-row ${f.visibility}`}>
                <div>
                  <div style={{ cursor: "pointer", textDecoration: "underline", display: "flex", alignItems: "center", gap: 6 }} onClick={() => download(f)}>
                    <Download size={13} /> {f.filename}
                  </div>
                  <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>by {f.uploaded_by_name}</div>
                  <span className={`vis-tag ${f.visibility}`} style={{ marginTop: 4, display: "inline-flex" }}>{f.visibility === "client_visible" ? "Client" : "Internal"}</span>
                  {f.approval_status && <span className={`pill approval-${f.approval_status}`} style={{ marginLeft: 6 }}>{f.approval_status.replace("_", " ")}</span>}
                </div>
                {session.role === "client_user" && f.visibility === "client_visible" && (
                  <div style={{ display: "flex", gap: 6 }}>
                    <button className="btn" onClick={() => setApproval(f.id, "approved")}>Approve</button>
                    <button className="btn secondary" onClick={() => setApproval(f.id, "needs_changes")}>Needs changes</button>
                  </div>
                )}
              </div>
            ))}
            {files.length === 0 && <p className="muted">No files yet.</p>}
            {canWriteFully && (
              <form onSubmit={submitFile} style={{ display: "flex", gap: 8, marginTop: 8, alignItems: "center" }}>
                <input ref={fileInputRef} type="file" required style={{ flex: 1 }} />
                <select value={fileVisibility} onChange={(e) => setFileVisibility(e.target.value)}>
                  <option value="internal">Internal</option>
                  <option value="client_visible">Client-visible</option>
                </select>
                <button className="btn" disabled={uploading}><Paperclip size={13} /> {uploading ? "Uploading..." : "Upload"}</button>
              </form>
            )}

            {canWriteFully && (
              <>
                <div className="section-title">Time logged</div>
                {timeEntries.map((t) => (
                  <div key={t.id} className="muted" style={{ fontSize: 13, marginBottom: 6, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    {editingEntry?.id === t.id ? (
                      <div style={{ display: "flex", gap: 6, alignItems: "center", flex: 1 }}>
                        <input type="number" min="1" value={editingEntry.duration_minutes}
                          onChange={(e) => setEditingEntry({ ...editingEntry, duration_minutes: e.target.value })}
                          style={{ width: 70, border: "1px solid var(--line)", borderRadius: 6, padding: "4px 6px" }} />
                        <span>min</span>
                        <input value={editingEntry.note || ""} onChange={(e) => setEditingEntry({ ...editingEntry, note: e.target.value })}
                          style={{ flex: 1, border: "1px solid var(--line)", borderRadius: 6, padding: "4px 6px" }} />
                        <button className="btn" style={{ padding: "4px 8px" }} onClick={saveEditedEntry}><Check size={12} /></button>
                      </div>
                    ) : (
                      <>
                        <span>
                          {(t.duration_minutes / 60).toFixed(1)}h — {t.note || "no note"} ({t.date})
                          {t.assignee_user_id_at_time && <> · assigned to {memberName(t.assignee_user_id_at_time)} at the time</>}
                          {t.edited_at && <em> (edited)</em>}
                        </span>
                        <button className="btn secondary" style={{ padding: "3px 7px" }} onClick={() => setEditingEntry({ id: t.id, duration_minutes: t.duration_minutes, note: t.note })}>
                          <Pencil size={11} />
                        </button>
                      </>
                    )}
                  </div>
                ))}
                <form onSubmit={submitTime} style={{ display: "flex", gap: 8, marginTop: 8 }}>
                  <input type="number" min="1" placeholder="minutes" required value={timeMinutes} onChange={(e) => setTimeMinutes(e.target.value)} style={{ width: 90, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
                  <input placeholder="note (optional)" value={timeNote} onChange={(e) => setTimeNote(e.target.value)} style={{ flex: 1, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
                  <button className="btn"><Clock size={13} /> Log time</button>
                </form>
              </>
            )}

            <div className="section-title">Comments</div>
            <div className="chat-thread">
              {comments.map((c) => {
                if (c.is_system) {
                  return <div key={c.id} className="chat-bubble system">{c.body}</div>;
                }
                const side = sideFor(c.author_is_client);
                return (
                  <div key={c.id} className={`chat-row side-${side}`}>
                    <div className="chat-bubble">
                      <div className="chat-author">{c.author_name}</div>
                      {c.body}
                      <div className="chat-time">{new Date(c.created_at).toLocaleString()}</div>
                    </div>
                  </div>
                );
              })}
              {comments.length === 0 && <p className="muted">No comments yet.</p>}
            </div>

            <form onSubmit={submitComment} style={{ marginTop: 10 }}>
              <textarea rows={2} required placeholder="Write a comment..." value={newComment} onChange={(e) => setNewComment(e.target.value)}
                style={{ width: "100%", border: "1px solid var(--line)", borderRadius: 6, padding: 8, marginBottom: 8 }} />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                {canWriteFully ? (
                  <select value={commentVisibility} onChange={(e) => setCommentVisibility(e.target.value)}>
                    <option value="client_visible">Client-visible</option>
                    <option value="internal">Internal only</option>
                  </select>
                ) : <span className="muted">Visible to the agency team</span>}
                <button className="btn"><Send size={13} /> Post comment</button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
