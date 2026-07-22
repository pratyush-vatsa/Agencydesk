import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";

export default function Login() {
  const { login, contexts, selectContext } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [stage, setStage] = useState("credentials"); // credentials | pick-context
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function handleLogin(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const ctxs = await login(email, password);
      if (ctxs.length === 0) {
        setError("This account has no active access anywhere. Ask an admin for an invite.");
      } else if (ctxs.length === 1) {
        await selectContext(ctxs[0]);
        navigate("/");
      } else {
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
    try {
      await selectContext(ctx);
      navigate("/");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="login-card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 24 }}>
          <span style={{ width: 12, height: 12, borderRadius: "50%", background: "var(--teal)", display: "inline-block" }} />
          <h2>AgencyDesk</h2>
        </div>

        {error && <div className="error-banner">{error}</div>}

        {stage === "credentials" && (
          <form onSubmit={handleLogin}>
            <div className="field">
              <label>Email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@agency.com" />
            </div>
            <div className="field">
              <label>Password</label>
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button className="btn" style={{ width: "100%" }} disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
            <p className="muted" style={{ marginTop: 16 }}>
              Seeded logins (password: password123): admin@pixelco.dev, dev@pixelco.dev,
              admin@northwind.dev, jordan@sharedcontact.dev (client contact in both agencies).
            </p>
          </form>
        )}

        {stage === "pick-context" && (
          <div>
            <p className="muted" style={{ marginBottom: 14 }}>
              This account has access in more than one place. Choose where you want to go:
            </p>
            {contexts.map((ctx, i) => (
              <div key={i} className="context-option" onClick={() => pick(ctx)}>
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
