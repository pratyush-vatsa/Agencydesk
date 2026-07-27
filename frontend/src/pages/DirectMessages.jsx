import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Send, Paperclip, Smile } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const QUICK_EMOJI = ["👍", "❤️", "😂", "🎉", "👀", "✅"];
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function DirectMessages() {
  const { session } = useAuth();
  const [params] = useSearchParams();
  const [conversations, setConversations] = useState(null);
  const [members, setMembers] = useState([]);
  const [activeUserId, setActiveUserId] = useState(params.get("with") || null);
  const [activeTaskId] = useState(params.get("task_id") || null);
  const [activeProjectId] = useState(params.get("project_id") || null);
  const [thread, setThread] = useState(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [pickerFor, setPickerFor] = useState(null);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const bottomRef = useRef(null);

  async function loadConversations() {
    try {
      setConversations(await api.listConversations(session.access_token));
      setMembers(await api.listTeamMembers(session.access_token));
    } catch (err) { setError(err.message); }
  }

  async function loadThread(silent = false) {
    if (!activeUserId) return;
    try {
      setThread(await api.getDirectThread(session.access_token, activeUserId, activeTaskId, activeProjectId));
    } catch (err) { if (!silent) setError(err.message); }
  }

  useEffect(() => { loadConversations(); }, []);
  useEffect(() => {
    loadThread();
    const interval = setInterval(() => loadThread(true), 4000);
    return () => clearInterval(interval);
  }, [activeUserId, activeTaskId, activeProjectId]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [thread]);

  function nameFor(userId) {
    const m = members.find((m) => m.user_id === userId);
    return m ? m.name : "Unknown";
  }

  async function send(e) {
    e.preventDefault();
    if (!text.trim() || !activeUserId) return;
    try {
      await api.sendDirectMessage(session.access_token, {
        recipient_user_id: activeUserId, body: text, task_id: activeTaskId, project_id: activeProjectId,
      });
      setText("");
      loadThread();
      loadConversations();
    } catch (err) { setError(err.message); }
  }

  async function handleFilePick(e) {
    const file = e.target.files?.[0];
    if (!file || !activeUserId) return;
    setUploading(true);
    try {
      await api.sendDirectMessageWithAttachment(session.access_token, {
        recipientUserId: activeUserId, caption: "", taskId: activeTaskId, projectId: activeProjectId, fileObj: file,
      });
      loadThread();
    } catch (err) { setError(err.message); }
    finally { setUploading(false); fileInputRef.current.value = ""; }
  }

  async function react(messageId, emoji) {
    try {
      await api.toggleDirectMessageReaction(session.access_token, messageId, emoji);
      setPickerFor(null);
      loadThread();
    } catch (err) { setError(err.message); }
  }

  function isImage(t) { return t?.startsWith("image/"); }
  function isVideo(t) { return t?.startsWith("video/"); }
  function isAudio(t) { return t?.startsWith("audio/"); }

  const otherStaff = members.filter((m) => m.user_id !== session.user_id && m.status === "active");

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Private messages</h1>
          <p className="muted" style={{ marginTop: 6 }}>One-on-one with a colleague - optionally about a specific task or project.</p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}

      <div className="dm-layout" style={{ display: "grid", gridTemplateColumns: "260px 1fr", gap: 16 }}>
        <div className="card" style={{ padding: 0, maxHeight: 560, overflow: "auto" }}>
          <div style={{ padding: 12, borderBottom: "1px solid var(--line)" }}>
            <select value="" onChange={(e) => e.target.value && setActiveUserId(e.target.value)}
                    style={{ width: "100%" }}>
              <option value="">Start a new conversation...</option>
              {otherStaff.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
            </select>
          </div>
          {conversations?.map((c) => (
            <div key={`${c.other_user_id}-${c.task_id}-${c.project_id}`}
                 onClick={() => setActiveUserId(c.other_user_id)}
                 style={{ padding: "10px 14px", cursor: "pointer", borderBottom: "1px solid var(--line)",
                          background: activeUserId === c.other_user_id ? "var(--slate-wash)" : "transparent" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontWeight: 600, fontSize: 13 }}>{c.other_user_name}</span>
                {c.unread_count > 0 && <span className="pill" style={{ fontSize: 10 }}>{c.unread_count}</span>}
              </div>
              {(c.task_id || c.project_id) && <div className="muted" style={{ fontSize: 10.5 }}>Re: a specific {c.task_id ? "task" : "project"}</div>}
              <div className="muted" style={{ fontSize: 11.5, marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {c.last_message_body || "📎 Attachment"}
              </div>
            </div>
          ))}
          {conversations?.length === 0 && <p className="muted" style={{ padding: 14, fontSize: 12.5 }}>No conversations yet.</p>}
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", height: 560 }}>
          {!activeUserId && <p className="muted">Pick a colleague to start chatting.</p>}
          {activeUserId && (
            <>
              <div style={{ fontWeight: 600, marginBottom: 8, paddingBottom: 8, borderBottom: "1px solid var(--line)" }}>
                {nameFor(activeUserId)}
                {(activeTaskId || activeProjectId) && <span className="muted" style={{ fontWeight: 400, fontSize: 12 }}> · about a specific {activeTaskId ? "task" : "project"}</span>}
              </div>
              <div className="chat-thread" style={{ flex: 1, overflow: "auto" }}>
                {thread?.map((m) => {
                  const isMe = m.sender_user_id === session.user_id;
                  const attachmentUrl = m.attachment_url ? `${API_BASE}${m.attachment_url}` : null;
                  return (
                    <div key={m.id} className={`chat-row side-${isMe ? "right" : "left"}`}>
                      <div className="chat-bubble" style={{ position: "relative" }}>
                        {m.body && <div>{m.body}</div>}
                        {attachmentUrl && isImage(m.attachment_content_type) && (
                          <img src={attachmentUrl} alt={m.attachment_filename} style={{ maxWidth: 220, borderRadius: 8, marginTop: 6, display: "block" }} />
                        )}
                        {attachmentUrl && isVideo(m.attachment_content_type) && (
                          <video src={attachmentUrl} controls style={{ maxWidth: 220, borderRadius: 8, marginTop: 6, display: "block" }} />
                        )}
                        {attachmentUrl && isAudio(m.attachment_content_type) && (
                          <audio src={attachmentUrl} controls style={{ marginTop: 6, display: "block" }} />
                        )}
                        {attachmentUrl && !isImage(m.attachment_content_type) && !isVideo(m.attachment_content_type) && !isAudio(m.attachment_content_type) && (
                          <a href={attachmentUrl} target="_blank" rel="noreferrer" style={{ fontSize: 12.5, display: "block", marginTop: 6 }}>{m.attachment_filename}</a>
                        )}
                        {m.reactions.length > 0 && (
                          <div style={{ display: "flex", gap: 4, marginTop: 6 }}>
                            {m.reactions.map((r) => (
                              <span key={r.emoji} onClick={() => react(m.id, r.emoji)}
                                    style={{ cursor: "pointer", fontSize: 12, background: r.reacted_by_me ? "var(--teal-wash)" : "var(--slate-wash)",
                                             borderRadius: 10, padding: "1px 7px" }}>
                                {r.emoji} {r.count}
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="chat-time" style={{ display: "flex", justifyContent: "space-between" }}>
                          <span>{new Date(m.created_at).toLocaleString()}</span>
                          <span onClick={() => setPickerFor(pickerFor === m.id ? null : m.id)} style={{ cursor: "pointer" }}><Smile size={12} /></span>
                        </div>
                        {pickerFor === m.id && (
                          <div style={{ display: "flex", gap: 4, marginTop: 4, background: "var(--surface-2)", border: "1px solid var(--line-strong)",
                                        borderRadius: 8, padding: 4, position: "absolute", zIndex: 5, boxShadow: "var(--shadow-md)" }}>
                            {QUICK_EMOJI.map((e) => <span key={e} onClick={() => react(m.id, e)} style={{ cursor: "pointer" }}>{e}</span>)}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>
              <form onSubmit={send} style={{ display: "flex", gap: 8, marginTop: 10 }}>
                <input type="file" ref={fileInputRef} onChange={handleFilePick} style={{ display: "none" }} disabled={uploading} />
                <button type="button" className="btn secondary" onClick={() => fileInputRef.current.click()} disabled={uploading}>
                  <Paperclip size={14} />
                </button>
                <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message..."
                       style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }} />
                <button className="btn"><Send size={14} /></button>
              </form>
            </>
          )}
        </div>
      </div>
    </Shell>
  );
}
