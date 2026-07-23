import { useEffect, useState } from "react";
import { Globe, Mail, Phone, FolderKanban, Trash2, Save, X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

export default function ClientDetailModal({ client, onClose, onChanged }) {
  const { session } = useAuth();
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ name: "", website: "", contact_email: "", contact_phone: "", notes: "" });

  async function load() {
    try {
      const d = await api.getClientDetail(session.access_token, client.id);
      setDetail(d);
      setForm({
        name: d.name, website: d.website || "", contact_email: d.contact_email || "",
        contact_phone: d.contact_phone || "", notes: d.notes || "",
      });
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, [client.id]);

  async function save() {
    try {
      await api.updateClient(session.access_token, client.id, form);
      setEditing(false);
      load();
      onChanged?.();
    } catch (err) { setError(err.message); }
  }

  async function remove() {
    try {
      await api.deleteClient(session.access_token, client.id);
      onChanged?.();
      onClose();
    } catch (err) { setError(err.message); }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: 560 }} onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>{detail?.name || client.name}</h2>
          <button className="btn secondary" onClick={onClose}>Close</button>
        </div>
        {error && <div className="error-banner">{error}</div>}
        {!detail && <p className="muted"><span className="spinner"></span>Loading...</p>}

        {detail && !editing && (
          <>
            <div style={{ display: "grid", gap: 8, marginBottom: 20 }}>
              {detail.website && <div style={{ display: "flex", alignItems: "center", gap: 8 }}><Globe size={14} className="muted" /> {detail.website}</div>}
              {detail.contact_email && <div style={{ display: "flex", alignItems: "center", gap: 8 }}><Mail size={14} className="muted" /> {detail.contact_email}</div>}
              {detail.contact_phone && <div style={{ display: "flex", alignItems: "center", gap: 8 }}><Phone size={14} className="muted" /> {detail.contact_phone}</div>}
              {detail.notes && <p className="muted" style={{ marginTop: 6 }}>{detail.notes}</p>}
              {!detail.website && !detail.contact_email && !detail.contact_phone && !detail.notes && (
                <p className="muted">No details on file yet - click Edit to add some.</p>
              )}
            </div>

            <div className="section-title" style={{ marginTop: 0 }}>Portal contacts</div>
            {detail.contacts.length === 0 && <p className="muted">No client contacts have accepted an invite yet.</p>}
            {detail.contacts.map((c) => (
              <div key={c.user_id} style={{ fontSize: 13, marginBottom: 4 }}>{c.name} <span className="muted">· {c.email}</span></div>
            ))}

            <div className="section-title"><FolderKanban size={13} style={{ verticalAlign: -2 }} /> Projects</div>
            {detail.projects.length === 0 && <p className="muted">No projects yet for this client.</p>}
            {detail.projects.map((p) => (
              <div key={p.id} style={{ fontSize: 13, marginBottom: 4, fontWeight: 600 }}>{p.name}</div>
            ))}

            <div style={{ display: "flex", gap: 8, marginTop: 24 }}>
              <button className="btn secondary" onClick={() => setEditing(true)}>Edit details</button>
              <button className="btn danger" onClick={remove}><Trash2 size={13} /> Delete client</button>
            </div>
          </>
        )}

        {detail && editing && (
          <>
            <div className="field">
              <label>Name</label>
              <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="field">
              <label>Website</label>
              <input value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} placeholder="https://" />
            </div>
            <div className="field">
              <label>Contact email</label>
              <input value={form.contact_email} onChange={(e) => setForm({ ...form, contact_email: e.target.value })} />
            </div>
            <div className="field">
              <label>Contact phone</label>
              <input value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} />
            </div>
            <div className="field">
              <label>Notes</label>
              <textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn" onClick={save}><Save size={13} /> Save</button>
              <button className="btn secondary" onClick={() => setEditing(false)}><X size={13} /> Cancel</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
