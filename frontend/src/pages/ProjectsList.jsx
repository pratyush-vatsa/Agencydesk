import { useEffect, useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { Plus, FolderKanban, ClipboardList, MessageSquare, LayoutTemplate } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";
import FormFillModal from "../components/FormFillModal";
import ClientLogPanel from "../components/ClientLogPanel";

export default function ProjectsList() {
  const { session } = useAuth();
  const [projects, setProjects] = useState(null);
  const [clients, setClients] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [pendingForms, setPendingForms] = useState([]);
  const [activeFormRequest, setActiveFormRequest] = useState(null);
  const [showLog, setShowLog] = useState(false);
  const [messageProjectId, setMessageProjectId] = useState(null); // set when messaging about a specific project
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [name, setName] = useState("");
  const [clientId, setClientId] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  async function load(silent = false) {
    try {
      const p = await api.listProjects(session.access_token);
      setProjects(p);
      if (session.role !== "client_user") {
        setClients(await api.listClients(session.access_token));
        if (session.role === "agency_admin") {
          setTemplates(await api.listTemplates(session.access_token));
        }
      } else {
        setPendingForms(await api.listMyFormRequests(session.access_token));
      }
    } catch (err) {
      if (!silent) setError(err.message);
    }
  }

  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 5000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const fromTemplate = searchParams.get("template");
    if (fromTemplate) {
      setTemplateId(fromTemplate);
      setShowNew(true);
    }
  }, [searchParams]);

  async function createProject(e) {
    e.preventDefault();
    try {
      if (templateId) {
        await api.instantiateTemplate(session.access_token, templateId, clientId, name, startDate, dueDate);
      } else {
        await api.createProject(session.access_token, {
          name, client_id: clientId, start_date: startDate || null, due_date: dueDate || null,
        });
      }
      setShowNew(false);
      setName(""); setTemplateId(""); setStartDate(""); setDueDate("");
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Shell accent="teal">
      <div className="top-row">
        <div>
          <h1>Projects</h1>
          <p className="muted" style={{ marginTop: 6 }}>
            {session.role === "client_user" ? `Shared with ${session.client_name}` : session.agency_name}
          </p>
        </div>
        {session.role === "agency_admin" && (
          <div style={{ display: "flex", gap: 8 }}>
            <Link to="/templates" className="btn secondary"><LayoutTemplate size={15} /> Templates</Link>
            <button className="btn" onClick={() => setShowNew((s) => !s)}><Plus size={15} /> New project</button>
          </div>
        )}
        {session.role === "client_user" && (
          <button className="btn secondary" onClick={() => setShowLog(true)}>Message the agency</button>
        )}
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      {session.role === "client_user" && pendingForms.length > 0 && (
        <div style={{ marginBottom: 24 }}>
          <div className="section-title" style={{ marginTop: 0 }}>Forms to fill out</div>
          <div style={{ display: "grid", gap: 10 }}>
            {pendingForms.map((fr) => (
              <div key={fr.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <ClipboardList size={16} />
                  <span style={{ fontWeight: 600 }}>{fr.form.title}</span>
                </div>
                <button className="btn" onClick={() => setActiveFormRequest(fr)}>Fill out</button>
              </div>
            ))}
          </div>
        </div>
      )}

      {showNew && (
        <form className="card" style={{ marginBottom: 24, maxWidth: 420 }} onSubmit={createProject}>
          <div className="field">
            <label>Project name</label>
            <input required value={name} onChange={(e) => setName(e.target.value)} autoFocus />
          </div>
          <div className="field">
            <label>Client</label>
            <select required value={clientId} onChange={(e) => setClientId(e.target.value)}>
              <option value="">Select a client</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          {templates.length > 0 && (
            <div className="field">
              <label>Start from a template (optional)</label>
              <select value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
                <option value="">Blank project</option>
                {templates.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.task_count} tasks)</option>)}
              </select>
              {templateId && (
                <p className="field-hint">
                  Every task's start/due dates are calculated relative to the start date below.
                </p>
              )}
            </div>
          )}
          <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="field">
              <label>Start date</label>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div className="field">
              <label>Expected due date</label>
              <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
            </div>
          </div>
          <p className="field-hint" style={{ marginBottom: 12 }}>
            Both dates are visible to the client - if you change the due date later, they'll be notified.
          </p>
          <button className="btn">Create project</button>
          <button type="button" className="btn secondary" style={{ marginLeft: 8 }} onClick={() => setShowNew(false)}>Cancel</button>
        </form>
      )}

      {projects === null && <p className="muted"><span className="spinner"></span>Loading...</p>}
      {projects?.length === 0 && (
        <p className="muted">
          {session.role === "client_user"
            ? "No projects have been shared with you yet."
            : "No projects yet. Create one to get started."}
        </p>
      )}

      <div className="project-grid">
        {projects?.map((p) => (
          <div key={p.id} className="project-card" onClick={() => navigate(`/projects/${p.id}`)}>
            <div className="icon-badge"><FolderKanban size={20} /></div>
            <div>
              <div className="name">{p.name}</div>
              {session.role !== "client_user" && p.client_name && (
                <span className="pill" style={{ marginTop: 4, display: "inline-block" }}>{p.client_name}</span>
              )}
              {p.description && <p className="muted" style={{ marginTop: 4 }}>{p.description}</p>}
              {(p.start_date || p.due_date) && (
                <p className="muted" style={{ marginTop: 4, fontSize: 11.5 }}>
                  {p.start_date && `Starts ${p.start_date}`}{p.start_date && p.due_date && " · "}
                  {p.due_date && `Due ${p.due_date}`}
                </p>
              )}
            </div>
            {session.role === "client_user" && (
              <button className="btn secondary" style={{ alignSelf: "flex-start" }}
                      onClick={(e) => { e.stopPropagation(); setMessageProjectId(p.id); }}>
                <MessageSquare size={13} /> Message about this
              </button>
            )}
          </div>
        ))}
      </div>

      {activeFormRequest && (
        <FormFillModal
          formRequest={activeFormRequest}
          onClose={() => setActiveFormRequest(null)}
          onSubmitted={() => {
            setActiveFormRequest(null);
            setNotice("Thanks - your form was submitted.");
            load();
          }}
        />
      )}
      {showLog && (
        <ClientLogPanel client={{ id: session.client_id, name: session.client_name }} onClose={() => setShowLog(false)} />
      )}
      {messageProjectId && (
        <ClientLogPanel
          client={{ id: session.client_id, name: session.client_name }}
          initialProjectId={messageProjectId}
          onClose={() => setMessageProjectId(null)}
        />
      )}
    </Shell>
  );
}
