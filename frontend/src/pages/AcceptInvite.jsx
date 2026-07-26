import { useState, useEffect } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const { loginWithToken, selectContext } = useAuth();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [phone, setPhone] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingContexts, setPendingContexts] = useState(null);
  const [pendingToken, setPendingToken] = useState(null);
  const [invitePreview, setInvitePreview] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (token) api.previewInvite(token).then(setInvitePreview).catch(() => {});
  }, [token]);

  const isClientInvite = invitePreview?.role === "client_user";

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const accepted = await api.acceptInvite({
        token, name, password,
        job_title: jobTitle || null, phone: phone || null,
      });
      // We already have a valid identity token from accepting - no need to
      // send the person back through a login form and make them retype
      // what they just typed.
      const { contexts, loginToken } = await loginWithToken(accepted.login_token);
      if (contexts.length === 1) {
        await selectContext(contexts[0], loginToken);
        navigate("/");
      } else {
        setPendingContexts(contexts);
        setPendingToken(loginToken);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function pick(ctx) {
    setBusy(true);
    try {
      await selectContext(ctx, pendingToken);
      navigate("/");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="auth-shell">
        <AuthBrandPanel
          heading="You've been invited. Let's get you set up."
          sub="One password, and you're straight into the workspace you were invited to."
        />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
          {error && <div className="error-banner">{error}</div>}

          {!pendingContexts && (
            <form onSubmit={submit}>
              <h2 style={{ marginBottom: 6 }}>Create your account</h2>
              <p className="muted" style={{ marginBottom: 24 }}>
                Set your name and a password - you'll be signed straight in.
              </p>
              <div className="field">
                <label>Your name</label>
                <input required value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="Jordan Rivera" />
              </div>
              <div className="field">
                <label>Choose a password</label>
                <div className="password-field-wrap">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 6 characters"
                  />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((s) => !s)} tabIndex={-1}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
                <div className="field-hint">
                  Just needs to be 6+ characters - no capital letter or symbol required
                  (your browser may suggest a stronger one, but it's not mandatory here).
                </div>
              </div>

              <p className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
                {isClientInvite
                  ? "A couple of optional details so your agency contact knows who they're working with:"
                  : "If you're joining as agency staff, a couple of optional details for your team's records " +
                    "(your employee ID and department will be assigned by your admin after your first login):"}
              </p>
              <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div className="field">
                  <label>{isClientInvite ? "Your role at your company (optional)" : "Job title (optional)"}</label>
                  <input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)}
                         placeholder={isClientInvite ? "e.g. Marketing Director" : "e.g. Designer"} />
                </div>
                <div className="field">
                  <label>Phone (optional)</label>
                  <input value={phone} onChange={(e) => setPhone(e.target.value)} />
                </div>
              </div>

              <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                {busy ? "Setting up your account..." : "Accept & create account"}
              </button>
            </form>
          )}

          {pendingContexts && (
            <div>
              <h2 style={{ marginBottom: 6 }}>Account ready</h2>
              <p className="muted" style={{ marginBottom: 18 }}>
                This email has access in more than one place - choose where to go:
              </p>
              {pendingContexts.map((ctx, i) => (
                <div key={i} className="context-option" onClick={() => !busy && pick(ctx)}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{ctx.agency_name}</div>
                    <div className="muted">
                      {ctx.kind === "client" ? `Client contact · ${ctx.client_name}` : ctx.role.replace("_", " ")}
                    </div>
                  </div>
                  <span className="pill">{ctx.kind === "client" ? "client" : "agency"}</span>
                </div>
              ))}
            </div>
          )}
          </div>
        </div>
      </div>
    </div>
  );
}
