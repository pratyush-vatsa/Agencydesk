import { useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const DETAIL_LABELS = {
  actor: "By", task: "Task", project: "Project", comment: "Comment", file: "File",
  from: "From", to: "To", previous_assignee: "Previously assigned to", new_assignee: "Now assigned to",
  hours: "Hours", status: "Status", email: "Email", role: "Role", client: "Client", message: "Message",
  conversation: "About",
};

function formatDetail(detail) {
  if (!detail) return "";
  return Object.entries(detail)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${DETAIL_LABELS[k] || k}: ${v}`)
    .join("\n");
}

export default function NotificationBell() {
  const { session } = useAuth();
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
            {notifications.map((n) => (
              <div key={n.id} className={`notif-item ${n.read ? "" : "unread"}`} title={formatDetail(n.detail)}>
                <div style={{ fontWeight: 600, fontSize: 12.5 }}>{n.title}</div>
                {n.body && <div className="muted" style={{ fontSize: 12 }}>{n.body}</div>}
                {n.detail && <div className="notif-detail-hint">Hover for details</div>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
