import { Link } from "react-router-dom";
import Logo from "../components/Logo";

export default function Privacy() {
  return (
    <div style={{ minHeight: "100vh", background: "var(--paper)", padding: "48px 24px" }}>
      <div style={{ maxWidth: 720, margin: "0 auto", background: "#fff", borderRadius: 16, padding: 48, boxShadow: "var(--shadow-md)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
          <Logo size={26} /> <span style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: 18 }}>AgencyDesk</span>
        </div>
        <h1 style={{ marginBottom: 4 }}>Privacy Policy</h1>
        <p className="muted" style={{ marginBottom: 32 }}>Last updated: version 1.0</p>

        <div style={{ fontSize: 14, lineHeight: 1.7, color: "var(--ink)" }}>
          <p><strong>1. What we collect.</strong> Account information (name, email, hashed password), the agency/project/task data you and your team enter, and basic technical logs needed to operate the service.</p>
          <p><strong>2. How we use it.</strong> To operate your workspace, send transactional emails (invites, password resets, notifications), and, on paid plans, to process billing through our payment processor.</p>
          <p><strong>3. What we never do.</strong> We don't sell your data. We don't show it to another agency using the platform - every agency's data is isolated at the database level, enforced by the schema itself, not just application logic.</p>
          <p><strong>4. Third parties.</strong> We use a payment processor (Stripe) for billing and an email provider to send transactional emails. Neither receives more than the minimum needed to do their job.</p>
          <p><strong>5. Your rights.</strong> You can export everything you've personally authored at any time from Account Settings, and you can delete your account at any time. Deleting your account immediately scrubs your name, email, and password; some anonymized historical records remain (see our Terms of Service, section 6) so your former colleagues' project history stays intact.</p>
          <p><strong>6. Data retention.</strong> We keep your data as long as your account is active. If you delete your account, personal identifiers are removed immediately as described above.</p>
          <p><strong>7. Security.</strong> Passwords are hashed, never stored in plain text. We support two-factor authentication. All access is scoped by tenant at the database level.</p>
          <p><strong>8. Contact.</strong> Questions about this policy can be directed to your agency's admin, or to the platform operator if you're a platform-level account.</p>
          <p className="muted" style={{ marginTop: 32 }}>
            This is placeholder legal text for a demo/take-home project, not a reviewed legal
            document - a real deployment handling real personal data should have this policy
            drafted or reviewed by a lawyer familiar with applicable privacy law (GDPR, CCPA, etc).
          </p>
        </div>

        <Link to="/signup" className="btn secondary" style={{ marginTop: 32, display: "inline-flex" }}>Back to sign up</Link>
      </div>
    </div>
  );
}
