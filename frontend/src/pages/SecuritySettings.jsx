import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import { ShieldCheck, ShieldOff, CalendarDays, Download, Trash2, AlertTriangle } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function SecuritySettings() {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const [setupData, setSetupData] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [justChanged, setJustChanged] = useState(null); // local override right after enable/disable, before the session next refreshes
  const is2FAEnabled = justChanged !== null ? justChanged : session.totp_enabled;
  const [calendarStatus, setCalendarStatus] = useState(null);
  const [calendarEvents, setCalendarEvents] = useState(null);
  const [calendarEventsError, setCalendarEventsError] = useState("");
  const [myMembership, setMyMembership] = useState(null);
  const [exportBusy, setExportBusy] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  const [deleteBusy, setDeleteBusy] = useState(false);

  useEffect(() => {
    if (session.role !== "client_user") {
      api.getCalendarStatus(session.access_token).then(setCalendarStatus).catch(() => {});
      api.getMyMembership(session.access_token).then(setMyMembership).catch(() => {});
    }
    const params = new URLSearchParams(window.location.search);
    if (params.get("calendar") === "connected") setNotice("Google Calendar connected.");
    if (params.get("calendar") === "error") setError("Couldn't connect Google Calendar - please try again.");
  }, []);

  useEffect(() => {
    if (calendarStatus?.connected) {
      setCalendarEventsError("");
      api.getUpcomingCalendarEvents(session.access_token).then(setCalendarEvents)
        .catch((err) => setCalendarEventsError(err.message));
    }
  }, [calendarStatus?.connected]);

  async function connectCalendar() {
    setError("");
    try {
      const res = await api.connectCalendar(session.access_token);
      window.location.href = res.authorize_url;
    } catch (err) {
      setError(err.message.toLowerCase().includes("not configured")
        ? "Google Calendar isn't configured on this deployment yet - the operator needs to set GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET."
        : err.message);
    }
  }

  async function disconnectCalendar() {
    await api.disconnectCalendar(session.access_token);
    setCalendarStatus({ ...calendarStatus, connected: false });
  }

  async function exportData() {
    setError("");
    setExportBusy(true);
    try {
      const data = await api.exportMyData(session.access_token);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `agencydesk-my-data-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setExportBusy(false);
    }
  }

  async function deleteAccount(e) {
    e.preventDefault();
    setError("");
    setDeleteBusy(true);
    try {
      await api.deleteMyAccount(session.access_token, deletePassword);
      logout();
      navigate("/login");
    } catch (err) {
      setError(err.message);
      setDeleteBusy(false);
    }
  }

  async function startSetup() {
    setError(""); setNotice("");
    try {
      setSetupData(await api.setup2FA(session.access_token));
    } catch (err) { setError(err.message); }
  }

  async function confirmEnable(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.enable2FA(session.access_token, code);
      setJustChanged(true);
      setSetupData(null);
      setCode("");
      setNotice("Two-factor authentication is now enabled. You'll be asked for a code next time you sign in.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  async function disable(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.disable2FA(session.access_token, code);
      setJustChanged(false);
      setCode("");
      setNotice("Two-factor authentication has been turned off.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return (
    <Shell accent="plum">
      <div className="top-row">
        <div>
          <h1>Security</h1>
          <p className="muted" style={{ marginTop: 6 }}>Two-factor authentication for your account.</p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      <div className="card" style={{ maxWidth: 480 }}>
        {!setupData && !is2FAEnabled && (
          <>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
              <ShieldCheck size={20} color="var(--teal)" />
              <div>
                <div style={{ fontWeight: 600 }}>Two-factor authentication</div>
                <p className="muted" style={{ marginTop: 2 }}>Add a code from an authenticator app to your sign-in.</p>
              </div>
            </div>
            <button className="btn" onClick={startSetup}>Set up 2FA</button>
          </>
        )}

        {setupData && (
          <form onSubmit={confirmEnable}>
            <div className="section-title" style={{ marginTop: 0 }}>1. Scan this with your authenticator app</div>
            <p className="muted" style={{ marginBottom: 14 }}>
              Google Authenticator, Authy, 1Password, or any other TOTP app will work.
            </p>
            <div style={{ background: "#fff", padding: 16, borderRadius: 12, border: "1px solid var(--line)",
                          display: "inline-block", marginBottom: 16 }}>
              <QRCodeSVG value={setupData.provisioning_uri} size={168} />
            </div>
            <p className="muted" style={{ fontSize: 12, marginBottom: 20 }}>
              Can't scan? Choose "enter code manually" in your app and type this in instead:<br />
              <code style={{ background: "var(--slate-wash)", padding: "3px 8px", borderRadius: 6, fontSize: 12.5, letterSpacing: "0.04em" }}>
                {setupData.secret}
              </code>
            </p>

            <div className="section-title">2. Enter the 6-digit code it shows</div>
            <div className="field">
              <input required maxLength={6} value={code} onChange={(e) => setCode(e.target.value)}
                     placeholder="123456" style={{ letterSpacing: "0.3em", fontSize: 18, textAlign: "center", maxWidth: 160 }} />
            </div>
            <button className="btn" disabled={busy}>{busy ? "Verifying..." : "Enable 2FA"}</button>
          </form>
        )}

        {is2FAEnabled && (
          <form onSubmit={disable}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
              <ShieldOff size={20} color="var(--danger)" />
              <div style={{ fontWeight: 600 }}>2FA is enabled</div>
            </div>
            <p className="muted" style={{ marginBottom: 12 }}>Enter a current code to turn it off.</p>
            <div className="field">
              <input required maxLength={6} value={code} onChange={(e) => setCode(e.target.value)}
                     placeholder="123456" style={{ letterSpacing: "0.3em", fontSize: 18, textAlign: "center", maxWidth: 160 }} />
            </div>
            <button className="btn danger" disabled={busy}>{busy ? "Verifying..." : "Disable 2FA"}</button>
          </form>
        )}
      </div>

      {myMembership && (myMembership.employee_id || myMembership.department || myMembership.job_title || myMembership.phone) && (
        <div className="card" style={{ maxWidth: 480, marginTop: 20 }}>
          <div style={{ fontWeight: 600, marginBottom: 10 }}>Your employee record</div>
          <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, fontSize: 13 }}>
            {myMembership.employee_id && <div><span className="muted">Employee ID</span><br />{myMembership.employee_id}</div>}
            {myMembership.job_title && <div><span className="muted">Job title</span><br />{myMembership.job_title}</div>}
            {myMembership.department && <div><span className="muted">Department</span><br />{myMembership.department}</div>}
            {myMembership.phone && <div><span className="muted">Phone</span><br />{myMembership.phone}</div>}
          </div>
          <p className="muted" style={{ fontSize: 11, marginTop: 12 }}>
            Given when you accepted your invite - visible to any admin on your team's roster too.
          </p>
        </div>
      )}

      {session.role !== "client_user" && (
        <div className="card" style={{ maxWidth: 480, marginTop: 20 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
            <CalendarDays size={20} color="var(--teal)" />
            <div>
              <div style={{ fontWeight: 600 }}>Google Calendar</div>
              <p className="muted" style={{ marginTop: 2 }}>Sync task due dates and get real Meet links for project standups.</p>
            </div>
          </div>
          {calendarStatus?.connected ? (
            <>
              <p className="muted" style={{ marginBottom: 12 }}>Connected ({calendarStatus.provider}).</p>
              <div style={{ marginBottom: 14 }}>
                <div className="section-title" style={{ marginTop: 0, fontSize: 12.5 }}>Your upcoming events</div>
                {calendarEventsError && <p className="muted" style={{ fontSize: 11.5 }}>{calendarEventsError}</p>}
                {!calendarEventsError && calendarEvents === null && <p className="muted" style={{ fontSize: 12 }}><span className="spinner"></span>Loading...</p>}
                {calendarEvents?.length === 0 && <p className="muted" style={{ fontSize: 12 }}>Nothing on your calendar in the next few days.</p>}
                {calendarEvents?.map((ev) => (
                  <div key={ev.id} style={{ fontSize: 12.5, marginBottom: 6 }}>
                    <div style={{ fontWeight: 600 }}>{ev.summary}</div>
                    <div className="muted" style={{ fontSize: 11 }}>
                      {new Date(ev.start).toLocaleString()}
                      {ev.hangout_link && <> · <a href={ev.hangout_link} target="_blank" rel="noreferrer">Join Meet</a></>}
                    </div>
                  </div>
                ))}
              </div>
              <button className="btn danger" onClick={disconnectCalendar}>Disconnect</button>
            </>
          ) : (
            <button className="btn" onClick={connectCalendar}>Connect Google Calendar</button>
          )}
          {calendarStatus && !calendarStatus.configured_on_server && !calendarStatus.connected && (
            <p className="muted" style={{ fontSize: 11.5, marginTop: 10 }}>
              Not configured on this deployment yet - the operator needs to set GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET
              (see backend/.env.example). Task due dates and standups still work via in-app notifications either way.
            </p>
          )}
        </div>
      )}

      <div className="card" style={{ maxWidth: 480, marginTop: 20 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
          <Download size={20} color="var(--teal)" />
          <div>
            <div style={{ fontWeight: 600 }}>Your data</div>
            <p className="muted" style={{ marginTop: 2 }}>Download everything you've personally authored - comments, logged time, and uploaded files.</p>
          </div>
        </div>
        <button className="btn secondary" onClick={exportData} disabled={exportBusy}>
          <Download size={13} /> {exportBusy ? "Preparing..." : "Export my data"}
        </button>
      </div>

      <div className="card" style={{ maxWidth: 480, marginTop: 20, borderColor: "var(--danger)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
          <AlertTriangle size={20} color="var(--danger)" />
          <div>
            <div style={{ fontWeight: 600 }}>Delete account</div>
            <p className="muted" style={{ marginTop: 2 }}>Permanently scrubs your name, email, and password. This can't be undone.</p>
          </div>
        </div>

        {!showDeleteConfirm ? (
          <button className="btn danger" onClick={() => setShowDeleteConfirm(true)}>
            <Trash2 size={13} /> Delete my account
          </button>
        ) : (
          <form onSubmit={deleteAccount}>
            <p className="muted" style={{ fontSize: 12.5, marginBottom: 14 }}>
              Your login is permanently blocked immediately. Comments and time entries you've already
              logged stay in place for your team's records, but will show as authored by "Deleted User"
              instead of your name from now on.
            </p>
            <div className="field">
              <label>Confirm your password</label>
              <input type="password" required value={deletePassword}
                     onChange={(e) => setDeletePassword(e.target.value)} autoFocus />
            </div>
            <div className="field">
              <label>Type DELETE to confirm</label>
              <input required value={deleteConfirmText} onChange={(e) => setDeleteConfirmText(e.target.value)}
                     placeholder="DELETE" />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn danger" disabled={deleteBusy || deleteConfirmText !== "DELETE"}>
                {deleteBusy ? "Deleting..." : "Permanently delete my account"}
              </button>
              <button type="button" className="btn secondary"
                      onClick={() => { setShowDeleteConfirm(false); setDeletePassword(""); setDeleteConfirmText(""); }}>
                Cancel
              </button>
            </div>
          </form>
        )}
      </div>
    </Shell>

  );
}
