import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../AuthContext";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function Signup() {
  const { loginWithToken, selectContext } = useAuth();
  const [form, setForm] = useState({ agency_name: "", name: "", email: "", password: "" });
  const [acceptedTos, setAcceptedTos] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    if (!acceptedTos) {
      setError("You need to accept the Terms of Service to continue.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await api.signup({ ...form, accepted_tos: acceptedTos });
      const { contexts, loginToken } = await loginWithToken(res.login_token);
      await selectContext(contexts[0], loginToken);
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
          heading="Start running your agency here."
          sub="Create your workspace in under a minute - free to start, upgrade whenever you outgrow it."
        />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
            {error && <div className="error-banner">{error}</div>}
            <form onSubmit={submit}>
              <h2 style={{ marginBottom: 6 }}>Create your agency</h2>
              <p className="muted" style={{ marginBottom: 24 }}>Already have an account? <Link to="/login" style={{ color: "var(--teal)", fontWeight: 600 }}>Sign in</Link></p>

              <div className="field">
                <label>Agency name</label>
                <input required value={form.agency_name} onChange={(e) => setForm({ ...form, agency_name: e.target.value })}
                       placeholder="Pixel & Co" autoFocus />
              </div>
              <div className="field">
                <label>Your name</label>
                <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </div>
              <div className="field">
                <label>Email</label>
                <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </div>
              <div className="field">
                <label>Password</label>
                <div className="password-field-wrap">
                  <input type={showPassword ? "text" : "password"} required minLength={6} value={form.password}
                         onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="At least 6 characters" />
                  <button type="button" className="password-toggle" onClick={() => setShowPassword((s) => !s)} tabIndex={-1}>
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12.5, marginBottom: 20, cursor: "pointer" }}>
                <input type="checkbox" checked={acceptedTos} onChange={(e) => setAcceptedTos(e.target.checked)}
                       style={{ marginTop: 2 }} />
                <span className="muted">
                  I agree to the <a href="/terms" target="_blank" style={{ color: "var(--teal)" }}>Terms of Service</a> and{" "}
                  <a href="/privacy" target="_blank" style={{ color: "var(--teal)" }}>Privacy Policy</a>.
                </span>
              </label>

              <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
                {busy ? "Creating your agency..." : "Create agency"}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
