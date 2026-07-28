import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function Login() {
  const { login, completeMfaLogin, selectContext, enterPlatform } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [stage, setStage] = useState("credentials");
  const [pendingContexts, setPendingContexts] = useState([]);
  const [pendingToken, setPendingToken] = useState(null);
  const [mfaToken, setMfaToken] = useState(null);
  const [mfaCode, setMfaCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [resendNotice, setResendNotice] = useState("");
  const navigate = useNavigate();

  async function resendVerification() {
    setResendNotice("");
    try {
      await api.resendVerificationByEmail(email);
      setResendNotice("If that email has an unverified account, a new link has been sent.");
    } catch {
      setResendNotice("If that email has an unverified account, a new link has been sent.");
    }
  }

  function afterIdentity(contexts, loginToken) {
    if (contexts.length === 0) {
      // No agency/client access at all - this might still be a platform
      // superadmin account with no agency membership of its own. Try that
      // before concluding the account genuinely has nowhere to go.
      enterPlatform(loginToken)
        .then(() => navigate("/platform"))
        .catch(() => setError("This account has no active access anywhere. Ask an admin for an invite."));
    } else if (contexts.length === 1) {
      selectContext(contexts[0], loginToken).then(() => navigate("/"));
    } else {
      setPendingContexts(contexts);
      setPendingToken(loginToken);
      setStage("pick-context");
    }
  }

  async function handleLogin(e) {
    e.preventDefault();
    setError("");
    setNeedsVerification(false);
    setResendNotice("");
    setBusy(true);
    try {
      const result = await login(email, password);
      if (result.mfaRequired) {
        setMfaToken(result.mfaToken);
        setStage("mfa");
      } else {
        afterIdentity(result.contexts, result.loginToken);
      }
    } catch (err) {
      setError(err.message);
      if (err.message?.toLowerCase().includes("verify your email")) {
        setNeedsVerification(true);
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleMfaSubmit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await completeMfaLogin(mfaToken, mfaCode);
      afterIdentity(result.contexts, result.loginToken);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function pick(ctx) {
    setBusy(true);
    setError("");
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
          heading="Client work, organized without the chaos."
          sub="One place for every agency's projects, clients, and the people who work on them - kept properly separate."
        />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
          {error && <div className="error-banner">{error}</div>}
          {needsVerification && !resendNotice && (
            <button type="button" className="btn secondary" style={{ marginBottom: 12 }} onClick={resendVerification}>
              Resend verification email
            </button>
          )}
          {resendNotice && <p className="muted" style={{ fontSize: 12.5, marginBottom: 12 }}>{resendNotice}</p>}

          {stage === "credentials" && (
            <form onSubmit={handleLogin}>
              <h2 style={{ marginBottom: 6 }}>Welcome back</h2>
              <p className="muted" style={{ marginBottom: 24 }}>Sign in to your agency workspace.</p>

              <div className="field">
                <label>Email</label>
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@agency.com" autoFocus />
              </div>
              <div className="field">
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <label>Password</label>
                  <Link to="/forgot-password" style={{ fontSize: 12, color: "var(--teal)", fontWeight: 600 }}>Forgot password?</Link>
                </div>
                <div className="password-field-wrap">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                  />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((s) => !s)} tabIndex={-1}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>
              <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                {busy ? "Signing in..." : "Sign in"}
              </button>
              <p className="muted" style={{ marginTop: 16, textAlign: "center" }}>
                New agency? <Link to="/signup" style={{ color: "var(--teal)", fontWeight: 600 }}>Create one</Link>
              </p>

              {import.meta.env.DEV && (
                <div className="seed-hint">
                  <div className="seed-hint-title">Seeded logins (local dev only - never shown in a production build)</div>
                  <p className="muted" style={{ fontSize: 12, marginTop: -6, marginBottom: 8, textTransform: "none" }}>
                    Password for all of them: whatever `python seed.py` printed in your terminal (a fresh
                    random one is generated every time you run it - set SEED_PASSWORD yourself if you want a fixed one).
                  </p>
                  <ul>
                    <li><code>admin@pixelco.dev</code> — agency admin</li>
                    <li><code>dev@pixelco.dev</code> — agency member</li>
                    <li><code>admin@northwind.dev</code> — a different agency</li>
                    <li><code>jordan@sharedcontact.dev</code> — client contact in both agencies</li>
                  </ul>
                </div>
              )}
            </form>
          )}

          {stage === "mfa" && (
            <form onSubmit={handleMfaSubmit}>
              <h2 style={{ marginBottom: 6 }}>Enter your authentication code</h2>
              <p className="muted" style={{ marginBottom: 24 }}>Open your authenticator app and enter the 6-digit code.</p>
              <div className="field">
                <label>Authentication code</label>
                <input required maxLength={6} value={mfaCode} onChange={(e) => setMfaCode(e.target.value)}
                       placeholder="123456" autoFocus style={{ letterSpacing: "0.3em", fontSize: 18, textAlign: "center" }} />
              </div>
              <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                {busy ? "Verifying..." : "Verify & sign in"}
              </button>
            </form>
          )}

          {stage === "pick-context" && (
            <div>
              <h2 style={{ marginBottom: 6 }}>Choose where to go</h2>
              <p className="muted" style={{ marginBottom: 18 }}>
                This account has access in more than one place.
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
