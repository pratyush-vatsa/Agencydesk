import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useAuth } from "../AuthContext";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function Login() {
  const { login, selectContext } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [stage, setStage] = useState("credentials"); // credentials | pick-context
  const [pendingContexts, setPendingContexts] = useState([]);
  const [pendingToken, setPendingToken] = useState(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function handleLogin(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const { contexts, loginToken } = await login(email, password);
      if (contexts.length === 0) {
        setError("This account has no active access anywhere. Ask an admin for an invite.");
      } else if (contexts.length === 1) {
        await selectContext(contexts[0], loginToken);
        navigate("/");
      } else {
        setPendingContexts(contexts);
        setPendingToken(loginToken);
        setStage("pick-context");
      }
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

          {stage === "credentials" && (
            <form onSubmit={handleLogin}>
              <h2 style={{ marginBottom: 6 }}>Welcome back</h2>
              <p className="muted" style={{ marginBottom: 24 }}>Sign in to your agency workspace.</p>

              <div className="field">
                <label>Email</label>
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@agency.com" autoFocus />
              </div>
              <div className="field">
                <label>Password</label>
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

              <div className="seed-hint">
                <div className="seed-hint-title">Seeded logins</div>
                <p className="muted" style={{ fontSize: 12, marginTop: -6, marginBottom: 8, textTransform: "none" }}>
                  Password for all of them: <code>password123</code>
                </p>
                <ul>
                  <li><code>admin@pixelco.dev</code> — agency admin</li>
                  <li><code>dev@pixelco.dev</code> — agency member</li>
                  <li><code>admin@northwind.dev</code> — a different agency</li>
                  <li><code>jordan@sharedcontact.dev</code> — client contact in both agencies</li>
                </ul>
              </div>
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
