import { useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { api } from "../api";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    try {
      await api.acceptInvite({ token, name, password });
      setDone(true);
      setTimeout(() => navigate("/login"), 1500);
    } catch (err) { setError(err.message); }
  }

  return (
    <div className="login-screen">
      <div className="login-card">
        <h2 style={{ marginBottom: 20 }}>Accept your invite</h2>
        {error && <div className="error-banner">{error}</div>}
        {done ? (
          <p>You're all set. Redirecting to sign in...</p>
        ) : (
          <form onSubmit={submit}>
            <div className="field">
              <label>Your name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="field">
              <label>Choose a password</label>
              <input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button className="btn" style={{ width: "100%" }}>Accept & create account</button>
          </form>
        )}
      </div>
    </div>
  );
}
