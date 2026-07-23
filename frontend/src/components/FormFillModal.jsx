import { useState } from "react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

export default function FormFillModal({ formRequest, onClose, onSubmitted }) {
  const { session } = useAuth();
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const form = formRequest.form;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.submitFormRequest(session.access_token, formRequest.id, answers);
      onSubmitted();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: 520 }} onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>{form.title}</h2>
          <button className="btn secondary" onClick={onClose}>Close</button>
        </div>
        {form.description && <p className="muted" style={{ marginBottom: 20 }}>{form.description}</p>}
        {error && <div className="error-banner">{error}</div>}

        <form onSubmit={submit}>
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
              ) : f.type === "file" ? (
                <div className="muted" style={{ fontSize: 12.5 }}>
                  File upload for this field happens after submitting - you'll be able to attach
                  files once this request is created.
                </div>
              ) : (
                <input value={answers[f.id] || ""} onChange={(e) => setAnswers({ ...answers, [f.id]: e.target.value })} />
              )}
            </div>
          ))}
          <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
            {busy ? "Submitting..." : "Submit"}
          </button>
        </form>
      </div>
    </div>
  );
}
