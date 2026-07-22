import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import Logo from "../components/Logo";

export default function Login() {
  const { login, selectContext } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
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
        // Pass the fresh token straight through - don't rely on state having
        // caught up yet.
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
      <div className="login-backdrop-shape" />
      <div className="login-card">
        <div className="login-brand">
          <Logo size={34} />
          <h2>AgencyDesk</h2>
        </div>
        <p className="muted" style={{ marginBottom: 22 }}>Client & project management for agencies.</p>

        {error && <div className="error-banner">{error}</div>}

        {stage === "credentials" && (
          <form onSubmit={handleLogin}>
            <div className="field">
              <label>Email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@agency.com" autoFocus />
            </div>
            <div className="field">
              <label>Password</label>
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button className="btn" style={{ width: "100%" }} disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
            <div className="seed-hint">
              <div className="seed-hint-title">Seeded logins <span className="muted">(password: password123)</span></div>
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
            <p className="muted" style={{ marginBottom: 14 }}>
              This account has access in more than one place. Choose where you want to go:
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
  );
}
