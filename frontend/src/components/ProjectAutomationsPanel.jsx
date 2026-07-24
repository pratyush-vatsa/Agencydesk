import { useEffect, useState } from "react";
import { Repeat, Video, Plus, Trash2 } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function ProjectAutomationsPanel({ projectId, members = [], onClose }) {
  const { session } = useAuth();
  const [recurring, setRecurring] = useState(null);
  const [standups, setStandups] = useState(null);
  const [error, setError] = useState("");

  const [rTitle, setRTitle] = useState("");
  const [rFrequency, setRFrequency] = useState("weekly");
  const [rDayOfWeek, setRDayOfWeek] = useState("0");
  const [rDayOfMonth, setRDayOfMonth] = useState("1");
  const [rAssignee, setRAssignee] = useState("");

  const [sFrequency, setSFrequency] = useState("daily");
  const [sTime, setSTime] = useState("09:00");
  const [sDayOfWeek, setSDayOfWeek] = useState("0");
  const [sLink, setSLink] = useState("");

  async function load() {
    try {
      const all = await api.listRecurringTasks(session.access_token);
      setRecurring(all.filter((r) => r.project_id === projectId));
      setStandups(await api.listStandups(session.access_token, projectId));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, [projectId]);

  async function createRecurring(e) {
    e.preventDefault();
    try {
      await api.createRecurringTask(session.access_token, {
        project_id: projectId, title: rTitle, frequency: rFrequency,
        day_of_week: rFrequency === "weekly" ? Number(rDayOfWeek) : null,
        day_of_month: rFrequency === "monthly" ? Number(rDayOfMonth) : null,
        assignee_user_id: rAssignee || null,
      });
      setRTitle("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function toggleRecurring(id, isActive) {
    await api.toggleRecurringTask(session.access_token, id, isActive);
    load();
  }
  async function deleteRecurring(id) {
    await api.deleteRecurringTask(session.access_token, id);
    load();
  }

  async function createStandup(e) {
    e.preventDefault();
    try {
      await api.createStandup(session.access_token, projectId, {
        frequency: sFrequency, time_of_day: sTime,
        day_of_week: sFrequency === "weekly" ? Number(sDayOfWeek) : null,
        meeting_link: sLink || null,
      });
      setSLink("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function toggleStandup(id, isActive) {
    await api.toggleStandup(session.access_token, id, isActive);
    load();
  }
  async function deleteStandup(id) {
    await api.deleteStandup(session.access_token, id);
    load();
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: 620 }} onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>Automations</h2>
          <button className="btn secondary" onClick={onClose}>Close</button>
        </div>
        {error && <div className="error-banner">{error}</div>}

        <div className="section-title" style={{ marginTop: 0 }}><Repeat size={13} style={{ verticalAlign: -2 }} /> Recurring tasks</div>
        {recurring?.map((r) => (
          <div key={r.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div>{r.title}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {r.frequency === "weekly" ? `Weekly on ${DAYS[r.day_of_week]}` : `Monthly on day ${r.day_of_month}`}
                {" · next "}{new Date(r.next_run_at).toLocaleDateString()}
              </div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button className="btn secondary" style={{ padding: "4px 8px", fontSize: 11.5 }}
                      onClick={() => toggleRecurring(r.id, !r.is_active)}>{r.is_active ? "Pause" : "Resume"}</button>
              <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => deleteRecurring(r.id)}><Trash2 size={12} /></button>
            </div>
          </div>
        ))}
        {recurring?.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>None yet.</p>}
        <form onSubmit={createRecurring} style={{ marginBottom: 24 }}>
          <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr", gap: 8, marginBottom: 8 }}>
            <input required placeholder="Task title (e.g. Weekly check-in)" value={rTitle} onChange={(e) => setRTitle(e.target.value)} />
            <select value={rFrequency} onChange={(e) => setRFrequency(e.target.value)}>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
            </select>
            {rFrequency === "weekly" ? (
              <select value={rDayOfWeek} onChange={(e) => setRDayOfWeek(e.target.value)}>
                {DAYS.map((d, i) => <option key={i} value={i}>{d}</option>)}
              </select>
            ) : (
              <input type="number" min="1" max="28" value={rDayOfMonth} onChange={(e) => setRDayOfMonth(e.target.value)} />
            )}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <select value={rAssignee} onChange={(e) => setRAssignee(e.target.value)} style={{ flex: 1 }}>
              <option value="">Unassigned</option>
              {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
            </select>
            <button className="btn secondary"><Plus size={13} /> Add</button>
          </div>
        </form>

        <div className="section-title"><Video size={13} style={{ verticalAlign: -2 }} /> Standups</div>
        {standups?.map((s) => (
          <div key={s.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div>{s.frequency === "daily" ? "Daily" : `Weekly on ${DAYS[s.day_of_week]}`} at {s.time_of_day}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {s.meeting_link || "No meeting link set"} · next {new Date(s.next_run_at).toLocaleString()}
              </div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button className="btn secondary" style={{ padding: "4px 8px", fontSize: 11.5 }}
                      onClick={() => toggleStandup(s.id, !s.is_active)}>{s.is_active ? "Pause" : "Resume"}</button>
              <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => deleteStandup(s.id)}><Trash2 size={12} /></button>
            </div>
          </div>
        ))}
        {standups?.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>None yet - everyone on this project will be notified at the scheduled time.</p>}
        <form onSubmit={createStandup}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 8 }}>
            <select value={sFrequency} onChange={(e) => setSFrequency(e.target.value)}>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
            {sFrequency === "weekly" && (
              <select value={sDayOfWeek} onChange={(e) => setSDayOfWeek(e.target.value)}>
                {DAYS.map((d, i) => <option key={i} value={i}>{d}</option>)}
              </select>
            )}
            <input type="time" value={sTime} onChange={(e) => setSTime(e.target.value)} />
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <input placeholder="Meeting link (Meet/Zoom) - optional if Calendar is connected" value={sLink}
                   onChange={(e) => setSLink(e.target.value)} style={{ flex: 1 }} />
            <button className="btn secondary"><Plus size={13} /> Add</button>
          </div>
        </form>
      </div>
    </div>
  );
}
