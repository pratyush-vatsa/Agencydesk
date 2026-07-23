import { useState } from "react";
import { Paperclip, Check } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

export default function FormFillModal({ formRequest, onClose, onSubmitted }) {
  const { session } = useAuth();
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submissionId, setSubmissionId] = useState(null);
  const [uploadedFiles, setUploadedFiles] = useState([]); // {fieldId, filename}
  const [uploadingField, setUploadingField] = useState(null);
  const form = formRequest.form;

  const fileFields = form.fields.filter((f) => f.type === "file");

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await api.submitFormRequest(session.access_token, formRequest.id, answers);
      if (fileFields.length > 0) {
        // Files attach in a follow-up step, once the submission actually
        // exists to attach them to.
        setSubmissionId(res.submission_id);
      } else {
        onSubmitted();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadFile(fieldId, fileObj) {
    setUploadingField(fieldId);
    setError("");
    try {
      const uploaded = await api.uploadSubmissionFile(session.access_token, submissionId, fileObj);
      setUploadedFiles((prev) => [...prev, { fieldId, filename: uploaded.filename }]);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploadingField(null);
    }
  }

  // ---- stage 2: attach files now that the submission exists ----
  if (submissionId) {
    return (
      <div className="modal-backdrop" onClick={onClose}>
        <div className="modal" style={{ width: 480 }} onClick={(e) => e.stopPropagation()}>
          <div className="top-row" style={{ marginBottom: 8 }}>
            <h2>Attach files</h2>
          </div>
          <p className="muted" style={{ marginBottom: 20 }}>
            Your answers are submitted. Add any files for the fields below, then you're done.
          </p>
          {error && <div className="error-banner">{error}</div>}

          {fileFields.map((f) => {
            const attached = uploadedFiles.filter((u) => u.fieldId === f.id);
            return (
              <div className="field" key={f.id}>
                <label>{f.label}</label>
                {attached.map((a, i) => (
                  <div key={i} className="muted" style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
                    <Check size={13} color="var(--teal)" /> {a.filename}
                  </div>
                ))}
                <label className="btn secondary" style={{ width: "fit-content", cursor: "pointer" }}>
                  <Paperclip size={13} />
                  {uploadingField === f.id ? "Uploading..." : attached.length > 0 ? "Attach another" : "Choose file"}
                  <input
                    type="file" style={{ display: "none" }} disabled={uploadingField === f.id}
                    onChange={(e) => { if (e.target.files[0]) uploadFile(f.id, e.target.files[0]); e.target.value = ""; }}
                  />
                </label>
              </div>
            );
          })}

          <button className="btn" style={{ width: "100%", justifyContent: "center", marginTop: 12 }} onClick={onSubmitted}>
            Done
          </button>
        </div>
      </div>
    );
  }

  // ---- stage 1: answer the questions ----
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
                  You'll attach the actual file right after submitting these answers.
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
