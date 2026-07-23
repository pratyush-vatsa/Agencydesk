import { useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { api } from "../api";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.resetPassword(token, password);
      setDone(true);
      setTimeout(() => navigate("/login"), 1800);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="auth-shell">
        <AuthBrandPanel heading="Set a new password" sub="Almost done - pick something you haven't used before." />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
            {error && <div className="error-banner">{error}</div>}
            {done ? (
              <p>Password updated. Redirecting you to sign in...</p>
            ) : (
              <form onSubmit={submit}>
                <h2 style={{ marginBottom: 24 }}>Choose a new password</h2>
                <div className="field">
                  <label>New password</label>
                  <div className="password-field-wrap">
                    <input type={showPassword ? "text" : "password"} required minLength={6} value={password}
                           onChange={(e) => setPassword(e.target.value)} placeholder="At least 6 characters" autoFocus />
                    <button type="button" className="password-toggle" onClick={() => setShowPassword((s) => !s)} tabIndex={-1}>
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>
                <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                  {busy ? "Updating..." : "Update password"}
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
