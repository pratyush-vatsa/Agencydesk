import { useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function TeamChat() {
  const { session } = useAuth();
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  async function load(silent = false) {
    try {
      setMessages(await api.listTeamChat(session.access_token));
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 4000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    try {
      await api.postTeamChat(session.access_token, text);
      setText("");
      load();
    } catch (err) { setError(err.message); }
  }

  return (
    <Shell accent="indigo">
      <div className="top-row">
        <div>
          <h1>Team chat</h1>
          <p className="muted" style={{ marginTop: 6 }}>Internal chat for {session.agency_name} - not visible to any client.</p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ maxWidth: 640 }}>
        <div className="chat-thread" style={{ maxHeight: 460 }}>
          {messages === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
          {messages?.length === 0 && <p className="muted">No messages yet - say hello.</p>}
          {messages?.map((m) => {
            const isMe = m.author_id === session.user_id;
            return (
              <div key={m.id} className={`chat-row side-${isMe ? "right" : "left"}`}>
                <div className="chat-bubble">
                  <div className="chat-author">{m.author_name}</div>
                  {m.body}
                  <div className="chat-time">{new Date(m.created_at).toLocaleString()}</div>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>
        <form onSubmit={send} style={{ display: "flex", gap: 8, marginTop: 14 }}>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message the team..."
                 style={{ flex: 1, border: "1.5px solid var(--line)", borderRadius: 8, padding: "9px 12px" }} />
          <button className="btn"><Send size={14} /></button>
        </form>
      </div>
    </Shell>
  );
}
