import { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { ShieldCheck, ShieldOff } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function SecuritySettings() {
  const { session } = useAuth();
  const [setupData, setSetupData] = useState(null);
  const [code, setCode] = useState("");
  const [enabled, setEnabled] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function startSetup() {
    setError(""); setNotice("");
    try {
      setSetupData(await api.setup2FA(session.access_token));
    } catch (err) { setError(err.message); }
  }

  async function confirmEnable(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.enable2FA(session.access_token, code);
      setEnabled(true);
      setSetupData(null);
      setCode("");
      setNotice("Two-factor authentication is now enabled. You'll be asked for a code next time you sign in.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  async function disable(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.disable2FA(session.access_token, code);
      setEnabled(false);
      setCode("");
      setNotice("Two-factor authentication has been turned off.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return (
    <Shell accent="plum">
      <div className="top-row">
        <div>
          <h1>Security</h1>
          <p className="muted" style={{ marginTop: 6 }}>Two-factor authentication for your account.</p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      <div className="card" style={{ maxWidth: 480 }}>
        {!setupData && enabled !== true && (
          <>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
              <ShieldCheck size={20} color="var(--teal)" />
              <div>
                <div style={{ fontWeight: 600 }}>Two-factor authentication</div>
                <p className="muted" style={{ marginTop: 2 }}>Add a code from an authenticator app to your sign-in.</p>
              </div>
            </div>
            <button className="btn" onClick={startSetup}>Set up 2FA</button>
          </>
        )}

        {setupData && (
          <form onSubmit={confirmEnable}>
            <div className="section-title" style={{ marginTop: 0 }}>1. Scan this with your authenticator app</div>
            <p className="muted" style={{ marginBottom: 14 }}>
              Google Authenticator, Authy, 1Password, or any other TOTP app will work.
            </p>
            <div style={{ background: "#fff", padding: 16, borderRadius: 12, border: "1px solid var(--line)",
                          display: "inline-block", marginBottom: 16 }}>
              <QRCodeSVG value={setupData.provisioning_uri} size={168} />
            </div>
            <p className="muted" style={{ fontSize: 12, marginBottom: 20 }}>
              Can't scan? Choose "enter code manually" in your app and type this in instead:<br />
              <code style={{ background: "var(--slate-wash)", padding: "3px 8px", borderRadius: 6, fontSize: 12.5, letterSpacing: "0.04em" }}>
                {setupData.secret}
              </code>
            </p>

            <div className="section-title">2. Enter the 6-digit code it shows</div>
            <div className="field">
              <input required maxLength={6} value={code} onChange={(e) => setCode(e.target.value)}
                     placeholder="123456" style={{ letterSpacing: "0.3em", fontSize: 18, textAlign: "center", maxWidth: 160 }} />
            </div>
            <button className="btn" disabled={busy}>{busy ? "Verifying..." : "Enable 2FA"}</button>
          </form>
        )}

        {enabled === true && (
          <form onSubmit={disable}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
              <ShieldOff size={20} color="var(--danger)" />
              <div style={{ fontWeight: 600 }}>2FA is enabled</div>
            </div>
            <p className="muted" style={{ marginBottom: 12 }}>Enter a current code to turn it off.</p>
            <div className="field">
              <input required maxLength={6} value={code} onChange={(e) => setCode(e.target.value)}
                     placeholder="123456" style={{ letterSpacing: "0.3em", fontSize: 18, textAlign: "center", maxWidth: 160 }} />
            </div>
            <button className="btn danger" disabled={busy}>{busy ? "Verifying..." : "Disable 2FA"}</button>
          </form>
        )}
      </div>
    </Shell>
  );
}
