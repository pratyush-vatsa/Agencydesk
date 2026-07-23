import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";
import { api } from "../api";
import Logo from "../components/Logo";

export default function PublicIntakeForm() {
  const { token } = useParams();
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    api.getPublicIntakeForm(token).then(setForm).catch((err) => setError(err.message));
  }, [token]);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.submitPublicIntakeForm(token, { submitter_name: name, submitter_email: email, answers });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (error && !form) {
    return (
      <div className="login-screen">
        <div className="login-card" style={{ width: 420 }}>
          <div className="error-banner">{error}</div>
        </div>
      </div>
    );
  }

  if (!form) {
    return <div className="login-screen"><p style={{ color: "#fff" }}>Loading...</p></div>;
  }

  return (
    <div className="login-screen">
      <div className="login-card" style={{ width: 480 }}>
        <div className="login-brand" style={{ marginBottom: 4 }}>
          <Logo size={28} />
          <span className="muted" style={{ fontSize: 13 }}>{form.agency_name}</span>
        </div>

        {done ? (
          <div style={{ textAlign: "center", padding: "24px 0" }}>
            <CheckCircle2 size={40} color="var(--teal)" style={{ marginBottom: 12 }} />
            <h2>Thanks, that's submitted</h2>
            <p className="muted" style={{ marginTop: 8 }}>{form.agency_name} will follow up soon.</p>
          </div>
        ) : (
          <form onSubmit={submit}>
            <h2 style={{ marginTop: 12, marginBottom: 6 }}>{form.title}</h2>
            {form.description && <p className="muted" style={{ marginBottom: 20 }}>{form.description}</p>}
            {error && <div className="error-banner">{error}</div>}

            <div className="field">
              <label>Your name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="field">
              <label>Your email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>

            {form.fields.map((f) => (
              <div className="field" key={f.id}>
                <label>{f.label}</label>
                {f.type === "textarea" ? (
                  <textarea rows={3} value={answers[f.id] || ""} onChange={(e) => setAnswers({ ...answers, [f.id]: e.target.value })} />
                ) : f.type === "select" ? (
                  <select value={answers[f.id] || ""} onChange={(e) => setAnswers({ ...answers, [f.id]: e.target.value })}>
                    <option value="">Choose one</option>
                    {(f.options || []).map((o) => <option key={o} value={o}>{o}</option>)}
                  </select>
                ) : (
                  <input value={answers[f.id] || ""} onChange={(e) => setAnswers({ ...answers, [f.id]: e.target.value })} />
                )}
              </div>
            ))}

            <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
              {busy ? "Submitting..." : "Submit"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
