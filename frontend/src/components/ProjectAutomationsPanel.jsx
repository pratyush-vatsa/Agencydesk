import { useEffect, useState } from "react";
import { Repeat, Video, Plus, Trash2 } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function ProjectAutomationsPanel({ projectId, members = [], onClose }) {
  const { session } = useAuth();
  const isAdmin = session.role === "agency_admin";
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

  function memberName(userId) {
    const m = members.find((m) => m.user_id === userId);
    return m ? m.name : "Someone";
  }

  async function load() {
    try {
      const all = await api.listRecurringTasks(session.access_token);
      setRecurring(all.filter((r) => r.project_id === projectId));
      if (isAdmin) {
        setStandups(await api.listStandups(session.access_token, projectId));
      }
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, [projectId]);

  async function createRecurring(e) {
    e.preventDefault();
    if (!rAssignee) { setError("Pick who this recurring task should be assigned to."); return; }
    setError("");
    try {
      await api.createRecurringTask(session.access_token, {
        project_id: projectId, title: rTitle, frequency: rFrequency,
        day_of_week: rFrequency === "weekly" ? Number(rDayOfWeek) : null,
        day_of_month: rFrequency === "monthly" ? Number(rDayOfMonth) : null,
        assignee_user_id: rAssignee,
      });
      setRTitle(""); setRAssignee("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function deleteRecurring(id) {
    try { await api.deleteRecurringTask(session.access_token, id); load(); }
    catch (err) { setError(err.message); }
  }

  async function createStandup(e) {
    e.preventDefault();
    if (!sLink.trim()) { setError("A meeting link is required to schedule a standup."); return; }
    setError("");
    try {
      await api.createStandup(session.access_token, projectId, {
        frequency: sFrequency, time_of_day: sTime,
        day_of_week: sFrequency === "weekly" ? Number(sDayOfWeek) : null,
        meeting_link: sLink,
      });
      setSLink("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function deleteStandup(id) {
    try { await api.deleteStandup(session.access_token, id); load(); }
    catch (err) { setError(err.message); }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: 620 }} onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>Automations</h2>
          <button className="btn secondary" onClick={onClose}>Close</button>
        </div>
        {error && <div className="error-banner">{error}</div>}

        <div className="section-title" style={{ marginTop: 0 }}>
          <Repeat size={13} style={{ verticalAlign: -2 }} /> Recurring tasks{!isAdmin && " assigned to you"}
        </div>
        {recurring?.map((r) => (
          <div key={r.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div>{r.title}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {r.frequency === "weekly" ? `Weekly on ${DAYS[r.day_of_week]}` : `Monthly on day ${r.day_of_month}`}
                {" · assigned to "}{memberName(r.assignee_user_id)}
                {" · next "}{new Date(r.next_run_at).toLocaleDateString()}
              </div>
            </div>
            {isAdmin && (
              <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => deleteRecurring(r.id)}><Trash2 size={12} /></button>
            )}
          </div>
        ))}
        {recurring?.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>None yet.</p>}
        {isAdmin && (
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
              <select required value={rAssignee} onChange={(e) => setRAssignee(e.target.value)} style={{ flex: 1 }}>
                <option value="">Assign to a project member... (required)</option>
                {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
              </select>
              <button className="btn secondary"><Plus size={13} /> Add</button>
            </div>
            {members.length === 0 && (
              <p className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>
                Nobody's on this project's team yet - add someone via the "Team" panel first.
              </p>
            )}
          </form>
        )}

        {isAdmin && (
          <>
        <div className="section-title"><Video size={13} style={{ verticalAlign: -2 }} /> Standups</div>
        {standups?.map((s) => (
          <div key={s.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div>{s.frequency === "daily" ? "Daily" : `Weekly on ${DAYS[s.day_of_week]}`} at {s.time_of_day}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {s.meeting_link} · next {new Date(s.next_run_at).toLocaleString()}
              </div>
            </div>
            <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => deleteStandup(s.id)}><Trash2 size={12} /></button>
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
            <input required placeholder="Meeting link (Meet/Zoom) - required" value={sLink}
                   onChange={(e) => setSLink(e.target.value)} style={{ flex: 1 }} />
            <button className="btn secondary"><Plus size={13} /> Add</button>
          </div>
        </form>
          </>
        )}
      </div>
    </div>
  );
}
