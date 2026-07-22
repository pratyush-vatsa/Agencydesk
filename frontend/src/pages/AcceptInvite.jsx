import { useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import Logo from "../components/Logo";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const { loginWithToken, selectContext } = useAuth();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingContexts, setPendingContexts] = useState(null);
  const [pendingToken, setPendingToken] = useState(null);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const accepted = await api.acceptInvite({ token, name, password });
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
      <div className="login-card">
        <div className="login-brand">
          <Logo size={34} />
          <h2>Accept your invite</h2>
        </div>
        {error && <div className="error-banner">{error}</div>}

        {!pendingContexts && (
          <form onSubmit={submit}>
            <p className="muted" style={{ marginBottom: 18 }}>
              Set your name and a password to create your account and get straight in.
            </p>
            <div className="field">
              <label>Your name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} autoFocus />
            </div>
            <div className="field">
              <label>Choose a password</label>
              <input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button className="btn" style={{ width: "100%" }} disabled={busy}>
              {busy ? "Setting up your account..." : "Accept & create account"}
            </button>
          </form>
        )}

        {pendingContexts && (
          <div>
            <p className="muted" style={{ marginBottom: 14 }}>
              Your account is ready. This email has access in more than one place - choose where to go:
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
