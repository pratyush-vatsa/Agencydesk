import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.forgotPassword(email);
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="auth-shell">
        <AuthBrandPanel heading="Forgot your password?" sub="No problem - we'll get you a reset link." />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
            {error && <div className="error-banner">{error}</div>}
            {done ? (
              <div>
                <h2 style={{ marginBottom: 10 }}>Check your email</h2>
                <p className="muted">
                  If an account exists for <strong>{email}</strong>, a password reset link is on its way.
                  It expires in 1 hour.
                </p>
                <Link to="/login" className="btn secondary" style={{ marginTop: 20, display: "inline-flex" }}>
                  Back to sign in
                </Link>
              </div>
            ) : (
              <form onSubmit={submit}>
                <h2 style={{ marginBottom: 6 }}>Reset your password</h2>
                <p className="muted" style={{ marginBottom: 24 }}>Enter your email and we'll send you a reset link.</p>
                <div className="field">
                  <label>Email</label>
                  <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
                </div>
                <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                  {busy ? "Sending..." : "Send reset link"}
                </button>
                <p className="muted" style={{ marginTop: 20, textAlign: "center" }}>
                  <Link to="/login" style={{ color: "var(--teal)", fontWeight: 600 }}>Back to sign in</Link>
                </p>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
