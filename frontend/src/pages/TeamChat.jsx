import { useEffect, useRef, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { Send, Paperclip, BarChart3, Smile, MessageCircle, Plus, X, Download } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const QUICK_EMOJI = ["👍", "❤️", "😂", "🎉", "👀", "✅"];
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function TeamChat() {
  const { session } = useAuth();
  const { projectId } = useParams();
  const [messages, setMessages] = useState(null);
  const [project, setProject] = useState(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [pickerFor, setPickerFor] = useState(null);
  const [showPollForm, setShowPollForm] = useState(false);
  const [pollQuestion, setPollQuestion] = useState("");
  const [pollOptions, setPollOptions] = useState(["", ""]);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const bottomRef = useRef(null);

  async function load(silent = false) {
    try {
      setMessages(await api.listTeamChat(session.access_token, projectId));
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  useEffect(() => {
    if (!projectId) return;
    api.getProject(session.access_token, projectId).then(setProject).catch(() => {});
  }, [projectId]);

  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 4000);
    return () => clearInterval(interval);
  }, [projectId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    try {
      await api.postTeamChat(session.access_token, projectId, text);
      setText("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function handleFilePick(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await api.sendTeamMessageWithAttachment(session.access_token, projectId, file, "");
      load();
    } catch (err) { setError(err.message); }
    finally { setUploading(false); fileInputRef.current.value = ""; }
  }

  async function react(messageId, emoji) {
    try {
      await api.toggleTeamMessageReaction(session.access_token, messageId, emoji);
      setPickerFor(null);
      load();
    } catch (err) { setError(err.message); }
  }

  async function createPoll(e) {
    e.preventDefault();
    const options = pollOptions.map((o) => o.trim()).filter(Boolean);
    if (options.length < 2) { setError("A poll needs at least 2 options."); return; }
    try {
      await api.createTeamPoll(session.access_token, projectId, pollQuestion, options);
      setShowPollForm(false); setPollQuestion(""); setPollOptions(["", ""]);
      load();
    } catch (err) { setError(err.message); }
  }

  async function vote(pollId, optionId) {
    try {
      await api.voteOnTeamPoll(session.access_token, pollId, optionId);
      load();
    } catch (err) { setError(err.message); }
  }

  function isImage(contentType) { return contentType?.startsWith("image/"); }
  function isVideo(contentType) { return contentType?.startsWith("video/"); }
  function isAudio(contentType) { return contentType?.startsWith("audio/"); }

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Team chat{project ? `: ${project.name}` : ""}</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            {projectId
              ? "Only staff assigned to this project can see this - not visible to any client."
              : "Every active member of your agency is in this channel automatically - not visible to any client."}
          </p>
        </div>
        <Link to="/direct-messages" className="btn secondary"><MessageCircle size={15} /> Private messages</Link>
      </div>
      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ maxWidth: 680 }}>
        <div className="chat-thread" style={{ maxHeight: 460 }}>
          {messages === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
          {messages?.length === 0 && <p className="muted">No messages yet - say hello.</p>}
          {messages?.map((m) => {
            const isMe = m.author_id === session.user_id;
            const attachmentUrl = m.attachment_url ? `${API_BASE}${m.attachment_url}` : null;
            return (
              <div key={m.id} className={`chat-row side-${isMe ? "right" : "left"}`}>
                <div className="chat-bubble" style={{ position: "relative" }}>
                  <div className="chat-author">{m.author_name}</div>

                  {m.body && <div>{m.body}</div>}

                  {attachmentUrl && isImage(m.attachment_content_type) && (
                    <img src={attachmentUrl} alt={m.attachment_filename} style={{ maxWidth: 240, borderRadius: 8, marginTop: 6, display: "block" }} />
                  )}
                  {attachmentUrl && isVideo(m.attachment_content_type) && (
                    <video src={attachmentUrl} controls style={{ maxWidth: 240, borderRadius: 8, marginTop: 6, display: "block" }} />
                  )}
                  {attachmentUrl && isAudio(m.attachment_content_type) && (
                    <audio src={attachmentUrl} controls style={{ marginTop: 6, display: "block" }} />
                  )}
                  {attachmentUrl && !isImage(m.attachment_content_type) && !isVideo(m.attachment_content_type) && !isAudio(m.attachment_content_type) && (
                    <a href={attachmentUrl} target="_blank" rel="noreferrer" style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 6, fontSize: 12.5 }}>
                      <Download size={13} /> {m.attachment_filename}
                    </a>
                  )}

                  {m.poll && (
                    <div style={{ marginTop: 8, minWidth: 200 }}>
                      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>{m.poll.question}</div>
                      {m.poll.options.map((o) => {
                        const total = m.poll.options.reduce((sum, x) => sum + x.votes, 0) || 1;
                        const pct = Math.round((o.votes / total) * 100);
                        const mine = m.poll.my_vote_option_id === o.id;
                        return (
                          <div key={o.id} onClick={() => vote(m.poll.id, o.id)}
                               style={{ cursor: "pointer", marginBottom: 4, fontSize: 12 }}>
                            <div style={{ display: "flex", justifyContent: "space-between" }}>
                              <span>{mine ? "✓ " : ""}{o.text}</span>
                              <span className="muted">{o.votes}</span>
                            </div>
                            <div style={{ background: "var(--slate-wash)", borderRadius: 4, height: 6, overflow: "hidden" }}>
                              <div style={{ width: `${pct}%`, background: mine ? "var(--teal)" : "var(--line)", height: "100%" }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {m.reactions.length > 0 && (
                    <div style={{ display: "flex", gap: 4, marginTop: 6, flexWrap: "wrap" }}>
                      {m.reactions.map((r) => (
                        <span key={r.emoji} onClick={() => react(m.id, r.emoji)}
                              style={{ cursor: "pointer", fontSize: 12, background: r.reacted_by_me ? "var(--teal-wash)" : "var(--slate-wash)",
                                       borderRadius: 10, padding: "1px 7px" }}>
                          {r.emoji} {r.count}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="chat-time" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span>{new Date(m.created_at).toLocaleString()}</span>
                    <span onClick={() => setPickerFor(pickerFor === m.id ? null : m.id)} style={{ cursor: "pointer" }}>
                      <Smile size={13} />
                    </span>
                  </div>
                  {pickerFor === m.id && (
                    <div style={{ display: "flex", gap: 4, marginTop: 4, background: "var(--surface-2)", border: "1px solid var(--line-strong)",
                                  borderRadius: 8, padding: 4, position: "absolute", zIndex: 5, boxShadow: "var(--shadow-md)" }}>
                      {QUICK_EMOJI.map((e) => (
                        <span key={e} onClick={() => react(m.id, e)} style={{ cursor: "pointer", fontSize: 15 }}>{e}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {showPollForm && (
          <form onSubmit={createPoll} className="card" style={{ marginTop: 12, background: "var(--slate-wash)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
              <div className="section-title" style={{ marginTop: 0 }}>New poll</div>
              <button type="button" className="btn secondary" style={{ padding: "2px 8px" }} onClick={() => setShowPollForm(false)}><X size={13} /></button>
            </div>
            <input required placeholder="Question" value={pollQuestion} onChange={(e) => setPollQuestion(e.target.value)}
                   style={{ width: "100%", marginBottom: 8, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
            {pollOptions.map((o, i) => (
              <input key={i} placeholder={`Option ${i + 1}`} value={o}
                     onChange={(e) => setPollOptions(pollOptions.map((x, idx) => idx === i ? e.target.value : x))}
                     style={{ width: "100%", marginBottom: 6, border: "1px solid var(--line)", borderRadius: 6, padding: "6px 8px" }} />
            ))}
            <div style={{ display: "flex", gap: 8 }}>
              <button type="button" className="btn secondary" onClick={() => setPollOptions([...pollOptions, ""])}>
                <Plus size={13} /> Add option
              </button>
              <button className="btn">Post poll</button>
            </div>
          </form>
        )}

        <form onSubmit={send} style={{ display: "flex", gap: 8, marginTop: 14, alignItems: "center" }}>
          <input type="file" ref={fileInputRef} onChange={handleFilePick} style={{ display: "none" }} disabled={uploading} />
          <button type="button" className="btn secondary" onClick={() => fileInputRef.current.click()} disabled={uploading} title="Attach a file">
            <Paperclip size={14} />
          </button>
          <button type="button" className="btn secondary" onClick={() => setShowPollForm((s) => !s)} title="Create a poll">
            <BarChart3 size={14} />
          </button>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message the team..."
                 style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }} />
          <button className="btn"><Send size={14} /></button>
        </form>
      </div>
    </Shell>
  );
}
