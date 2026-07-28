import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const DETAIL_LABELS = {
  actor: "By", task: "Task", project: "Project", comment: "Comment", file: "File",
  from: "From", to: "To", previous_assignee: "Previously assigned to", new_assignee: "Now assigned to",
  hours: "Hours", status: "Status", email: "Email", role: "Role", client: "Client", message: "Message",
  conversation: "About", preview: "Message",
};

// A few fields already get folded into the title text elsewhere, so
// repeating them again in the detail line underneath would just be noise -
// this keeps the detail line focused on genuinely NEW information.
const SKIP_IN_DETAIL_LINE = new Set(["actor", "task", "project"]);

function formatDetailLine(detail) {
  if (!detail) return "";
  return Object.entries(detail)
    .filter(([k, v]) => v !== null && v !== undefined && v !== "" && !SKIP_IN_DETAIL_LINE.has(k))
    .map(([k, v]) => `${DETAIL_LABELS[k] || k}: ${v}`)
    .join(" · ");
}

function timeAgo(isoString) {
  const seconds = Math.floor((Date.now() - new Date(isoString).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(isoString).toLocaleDateString();
}

export default function NotificationBell() {
  const { session } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unread, setUnread] = useState(0);
  const ref = useRef(null);

  async function refreshCount() {
    try {
      const res = await api.unreadNotificationCount(session.access_token);
      setUnread(res.count);
    } catch { /* silent - notifications are non-critical */ }
  }

  async function openDropdown() {
    setOpen((o) => !o);
    if (!open) {
      try {
        setNotifications(await api.listNotifications(session.access_token));
      } catch { /* silent */ }
    }
  }

  async function markAllRead() {
    try {
      await api.markAllNotificationsRead(session.access_token);
      setUnread(0);
      setNotifications((ns) => ns.map((n) => ({ ...n, read: true })));
    } catch { /* silent */ }
  }

  async function handleClick(n) {
    if (!n.read) {
      try {
        await api.markNotificationRead(session.access_token, n.id);
        setNotifications((ns) => ns.map((x) => (x.id === n.id ? { ...x, read: true } : x)));
        setUnread((u) => Math.max(0, u - 1));
      } catch { /* silent */ }
    }
    // Jump straight to whatever this notification is actually about,
    // instead of leaving the person to go hunt for it themselves.
    if (n.task_id && n.project_id) {
      navigate(`/projects/${n.project_id}?task=${n.task_id}`);
      setOpen(false);
    } else if (n.project_id) {
      navigate(`/projects/${n.project_id}`);
      setOpen(false);
    }
  }

  useEffect(() => {
    refreshCount();
    const interval = setInterval(refreshCount, 4000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    function onClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  return (
    <div className="notif-bell-wrap" ref={ref}>
      <button className="notif-bell" onClick={openDropdown}>
        <Bell size={17} />
        {unread > 0 && <span className="notif-badge">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div className="notif-dropdown">
          <div className="notif-dropdown-header">
            <span>Notifications</span>
            {unread > 0 && <button className="notif-mark-all" onClick={markAllRead}>Mark all read</button>}
          </div>
          {notifications.length === 0 && <div className="muted" style={{ padding: 16 }}>Nothing yet.</div>}
          <div className="notif-list">
            {notifications.map((n) => {
              const detailLine = formatDetailLine(n.detail);
              const isClickable = Boolean(n.project_id);
              return (
                <div
                  key={n.id}
                  className={`notif-item ${n.read ? "" : "unread"} ${isClickable ? "clickable" : ""}`}
                  onClick={() => handleClick(n)}
                >
                  <div className="notif-item-top">
                    <div style={{ fontWeight: 600, fontSize: 12.5 }}>{n.title}</div>
                    <span className="notif-time">{timeAgo(n.created_at)}</span>
                  </div>
                  {n.body && <div className="muted" style={{ fontSize: 12 }}>{n.body}</div>}
                  {detailLine && <div className="notif-detail-line">{detailLine}</div>}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
