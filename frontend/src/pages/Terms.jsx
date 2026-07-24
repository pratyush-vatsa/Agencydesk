import { Link } from "react-router-dom";
import Logo from "../components/Logo";

export default function Terms() {
  return (
    <div style={{ minHeight: "100vh", background: "var(--paper)", padding: "48px 24px" }}>
      <div style={{ maxWidth: 720, margin: "0 auto", background: "#fff", borderRadius: 16, padding: 48, boxShadow: "var(--shadow-md)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
          <Logo size={26} /> <span style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: 18 }}>AgencyDesk</span>
        </div>
        <h1 style={{ marginBottom: 4 }}>Terms of Service</h1>
        <p className="muted" style={{ marginBottom: 32 }}>Last updated: version 1.0</p>

        <div style={{ fontSize: 14, lineHeight: 1.7, color: "var(--ink)" }}>
          <p><strong>1. Acceptance of terms.</strong> By creating an account or using AgencyDesk, you agree to these Terms of Service. If you're signing up on behalf of an agency, you're confirming you have authority to bind that agency to these terms.</p>
          <p><strong>2. What AgencyDesk provides.</strong> AgencyDesk is a multi-tenant client and project management platform. Each agency's data is logically isolated from every other agency using the platform; agencies invite their own staff and clients into their own workspace.</p>
          <p><strong>3. Your responsibilities.</strong> You're responsible for the accuracy of information you enter, for keeping your login credentials secure, and for anything done under your account. Don't use the platform to store or share content you don't have the right to share.</p>
          <p><strong>4. Client portal access.</strong> Clients you invite into your workspace only see what you explicitly mark visible to them. You're responsible for correctly marking sensitive internal content as internal.</p>
          <p><strong>5. Billing.</strong> Paid plans are billed on a recurring basis through our payment processor. You can cancel anytime; your plan remains active until the end of the current billing period.</p>
          <p><strong>6. Data & deletion.</strong> You can export your data or delete your account at any time from Account Settings. Deleting your account anonymizes your personal information; historical records you authored (comments, logged time, files) remain associated with an anonymized entry rather than being removed entirely, to preserve the integrity of your agency's project history.</p>
          <p><strong>7. Termination.</strong> We may suspend or terminate access for accounts that violate these terms, abuse the platform, or fail to pay for a paid plan.</p>
          <p><strong>8. Disclaimer & limitation of liability.</strong> AgencyDesk is provided "as is" without warranties of any kind. We're not liable for indirect, incidental, or consequential damages arising from your use of the platform.</p>
          <p><strong>9. Changes to these terms.</strong> We may update these terms from time to time. Continued use of the platform after a change constitutes acceptance of the new terms.</p>
          <p className="muted" style={{ marginTop: 32 }}>
            This is placeholder legal text for a demo/take-home project, not a reviewed legal
            document - a real deployment should have these terms drafted or reviewed by a lawyer.
          </p>
        </div>

        <Link to="/signup" className="btn secondary" style={{ marginTop: 32, display: "inline-flex" }}>Back to sign up</Link>
      </div>
    </div>
  );
}
