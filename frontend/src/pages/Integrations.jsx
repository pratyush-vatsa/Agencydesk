import { useEffect, useState } from "react";
import { MessageCircle, Webhook, KeyRound, Trash2, Plus, Send, Palette } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function Integrations() {
  const { session } = useAuth();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [slackStatus, setSlackStatus] = useState(null);
  const [slackUrl, setSlackUrl] = useState("");

  const [webhooks, setWebhooks] = useState(null);
  const [eventTypes, setEventTypes] = useState([]);
  const [newWebhookUrl, setNewWebhookUrl] = useState("");
  const [newWebhookEvents, setNewWebhookEvents] = useState([]);
  const [newSecret, setNewSecret] = useState(null);

  const [apiKeys, setApiKeys] = useState(null);
  const [branding, setBranding] = useState(null);
  const [brandNameInput, setBrandNameInput] = useState("");
  const [logoBusy, setLogoBusy] = useState(false);
  const [newKeyName, setNewKeyName] = useState("");
  const [newRawKey, setNewRawKey] = useState(null);

  async function load() {
    try {
      setSlackStatus(await api.getSlackStatus(session.access_token));
      setWebhooks(await api.listWebhooks(session.access_token));
      setEventTypes(await api.listWebhookEventTypes(session.access_token));
      setApiKeys(await api.listApiKeys(session.access_token));
      const b = await api.getBranding(session.access_token);
      setBranding(b);
      setBrandNameInput(b.brand_name);
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

  async function saveBrandName(e) {
    e.preventDefault();
    try {
      await api.setBrandName(session.access_token, brandNameInput);
      load();
    } catch (err) { setError(err.message); }
  }

  async function uploadLogoFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setLogoBusy(true);
    try {
      await api.uploadLogo(session.access_token, file);
      load();
    } catch (err) { setError(err.message); }
    finally { setLogoBusy(false); }
  }

  async function removeLogo() {
    try { await api.removeLogo(session.access_token); load(); }
    catch (err) { setError(err.message); }
  }

  async function saveSlack(e) {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await api.setSlackWebhook(session.access_token, slackUrl);
      setSlackUrl("");
      load();
      setNotice("Slack webhook saved.");
    } catch (err) { setError(err.message); }
  }

  async function testSlack() {
    setError(""); setNotice("");
    try {
      await api.sendSlackTest(session.access_token);
      setNotice("Test message sent - check your Slack channel.");
    } catch (err) { setError(err.message); }
  }

  async function disconnectSlack() {
    await api.disconnectSlack(session.access_token);
    load();
  }

  function toggleEventType(type) {
    setNewWebhookEvents((prev) => prev.includes(type) ? prev.filter((t) => t !== type) : [...prev, type]);
  }

  async function createWebhook(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await api.createWebhook(session.access_token, newWebhookUrl, newWebhookEvents);
      setNewSecret(res.secret);
      setNewWebhookUrl(""); setNewWebhookEvents([]);
      load();
    } catch (err) { setError(err.message); }
  }

  async function deleteWebhook(id) {
    await api.deleteWebhook(session.access_token, id);
    load();
  }

  async function createKey(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await api.createApiKey(session.access_token, newKeyName);
      setNewRawKey(res.api_key);
      setNewKeyName("");
      load();
    } catch (err) { setError(err.message); }
  }

  async function revokeKey(id) {
    await api.revokeApiKey(session.access_token, id);
    load();
  }

  return (
    <Shell accent="amber">
      <div className="top-row">
        <div>
          <h1>Integrations</h1>
          <p className="muted" style={{ marginTop: 6 }}>Connect Slack, build your own automations, or pull your data programmatically.</p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      <div className="card" style={{ marginBottom: 24, maxWidth: 560 }}>
        <div className="section-title" style={{ marginTop: 0 }}><Palette size={13} style={{ verticalAlign: -2 }} /> Branding (white-label)</div>
        <p className="muted" style={{ marginBottom: 12, fontSize: 12.5 }}>
          Shown instead of "AgencyDesk" in your team's UI and the client portal. A custom subdomain
          or fully custom domain isn't something this deployment can provide (that's real DNS/hosting
          infrastructure) - name and logo give the white-label look without pretending to solve that.
        </p>
        {branding?.logo_url && (
          <div style={{ marginBottom: 12, display: "flex", alignItems: "center", gap: 12 }}>
            <img src={`${import.meta.env.VITE_API_URL || "http://localhost:8000"}${branding.logo_url}`}
                 alt="Agency logo" style={{ height: 40, borderRadius: 6 }} />
            <button className="btn secondary" onClick={removeLogo}><Trash2 size={13} /> Remove logo</button>
          </div>
        )}
        <div style={{ marginBottom: 14 }}>
          <label className="btn secondary" style={{ cursor: "pointer", display: "inline-flex" }}>
            {logoBusy ? "Uploading..." : "Upload logo"}
            <input type="file" accept="image/*" onChange={uploadLogoFile} style={{ display: "none" }} disabled={logoBusy} />
          </label>
        </div>
        <form onSubmit={saveBrandName} style={{ display: "flex", gap: 8 }}>
          <input value={brandNameInput} onChange={(e) => setBrandNameInput(e.target.value)} style={{ flex: 1 }} />
          <button className="btn">Save name</button>
        </form>
      </div>

      <div className="card" style={{ marginBottom: 24, maxWidth: 560 }}>
        <div className="section-title" style={{ marginTop: 0 }}><MessageCircle size={13} style={{ verticalAlign: -2 }} /> Slack</div>
        {slackStatus?.connected ? (
          <>
            <p className="muted" style={{ marginBottom: 12 }}>Connected · {slackStatus.webhook_url_preview}</p>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn secondary" onClick={testSlack}><Send size={13} /> Send test message</button>
              <button className="btn danger" onClick={disconnectSlack}>Disconnect</button>
            </div>
          </>
        ) : (
          <form onSubmit={saveSlack}>
            <p className="muted" style={{ marginBottom: 10, fontSize: 12.5 }}>
              In Slack: Settings → Incoming Webhooks → create one for a channel, then paste the URL here.
            </p>
            <div style={{ display: "flex", gap: 8 }}>
              <input required value={slackUrl} onChange={(e) => setSlackUrl(e.target.value)}
                     placeholder="https://hooks.slack.com/services/..." style={{ flex: 1 }} />
              <button className="btn">Connect</button>
            </div>
          </form>
        )}
      </div>

      <div className="card" style={{ marginBottom: 24, maxWidth: 560 }}>
        <div className="section-title" style={{ marginTop: 0 }}><Webhook size={13} style={{ verticalAlign: -2 }} /> Outgoing webhooks (Zapier / Make)</div>
        <p className="muted" style={{ marginBottom: 12, fontSize: 12.5 }}>
          Paste a Zapier "Catch Hook" or Make "Custom webhook" URL - every event you pick gets POSTed there,
          signed so you can verify it's really from AgencyDesk.
        </p>
        {webhooks?.map((w) => (
          <div key={w.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div style={{ wordBreak: "break-all" }}>{w.url}</div>
              <div className="muted" style={{ fontSize: 11.5 }}>{w.event_types.join(", ")}</div>
            </div>
            <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => deleteWebhook(w.id)}><Trash2 size={12} /></button>
          </div>
        ))}
        {newSecret && (
          <div className="card" style={{ background: "var(--teal-wash)", marginBottom: 12 }}>
            <p style={{ fontSize: 12.5, marginBottom: 4 }}>Signing secret (shown once - save it now):</p>
            <code style={{ fontSize: 12, wordBreak: "break-all" }}>{newSecret}</code>
          </div>
        )}
        <form onSubmit={createWebhook}>
          <input required value={newWebhookUrl} onChange={(e) => setNewWebhookUrl(e.target.value)}
                 placeholder="https://hooks.zapier.com/..." style={{ width: "100%", marginBottom: 8 }} />
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 10 }}>
            {eventTypes.map((t) => (
              <label key={t} style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 12.5, cursor: "pointer" }}>
                <input type="checkbox" checked={newWebhookEvents.includes(t)} onChange={() => toggleEventType(t)} /> {t}
              </label>
            ))}
          </div>
          <button className="btn" disabled={newWebhookEvents.length === 0}><Plus size={13} /> Add webhook</button>
        </form>
      </div>

      <div className="card" style={{ maxWidth: 560 }}>
        <div className="section-title" style={{ marginTop: 0 }}><KeyRound size={13} style={{ verticalAlign: -2 }} /> API keys</div>
        <p className="muted" style={{ marginBottom: 12, fontSize: 12.5 }}>
          Use a key as a Bearer token to reach the same API this app uses - pull your own data programmatically.
        </p>
        {apiKeys?.map((k) => (
          <div key={k.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, fontSize: 13 }}>
            <div>
              <div>{k.name} <span className="muted">({k.key_prefix}...)</span></div>
              <div className="muted" style={{ fontSize: 11 }}>
                {k.last_used_at ? `Last used ${new Date(k.last_used_at).toLocaleDateString()}` : "Never used"}
              </div>
            </div>
            <button className="btn secondary" style={{ padding: "4px 8px" }} onClick={() => revokeKey(k.id)}><Trash2 size={12} /></button>
          </div>
        ))}
        {newRawKey && (
          <div className="card" style={{ background: "var(--teal-wash)", marginBottom: 12 }}>
            <p style={{ fontSize: 12.5, marginBottom: 4 }}>Your new key (shown once - save it now):</p>
            <code style={{ fontSize: 12, wordBreak: "break-all" }}>{newRawKey}</code>
          </div>
        )}
        <form onSubmit={createKey} style={{ display: "flex", gap: 8 }}>
          <input required value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)} placeholder="e.g. Zapier integration" style={{ flex: 1 }} />
          <button className="btn"><Plus size={13} /> Generate key</button>
        </form>
      </div>
    </Shell>
  );
}
