import { useEffect, useState } from "react";
import { User } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

export default function AccountDetails() {
  const { session } = useAuth();
  const [details, setDetails] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getAccountDetails(session.access_token).then(setDetails).catch((err) => setError(err.message));
  }, []);

  function Field({ label, value }) {
    if (!value) return null;
    return (
      <div style={{ marginBottom: 10 }}>
        <div className="muted" style={{ fontSize: 11.5 }}>{label}</div>
        <div style={{ fontSize: 13.5 }}>{value}</div>
      </div>
    );
  }

  return (
    <Shell accent="teal">
      <div className="top-row">
        <div>
          <h1>Account details</h1>
          <p className="muted" style={{ marginTop: 6 }}>Everything you (or your admin) submitted when your account was set up.</p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {!details && !error && <p className="muted"><span className="spinner"></span>Loading...</p>}

      {details && (
        <div style={{ display: "grid", gap: 16, maxWidth: 640 }}>
          <div className="card">
            <div className="section-title" style={{ marginTop: 0 }}><User size={13} style={{ verticalAlign: -2 }} /> You</div>
            <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
              <Field label="Name" value={details.name} />
              <Field label="Email" value={details.email} />
              <Field label="Role" value={details.role.replace("_", " ")} />
            </div>
          </div>

          {details.agency && (
            <div className="card">
              <div className="section-title" style={{ marginTop: 0 }}>Your agency</div>
              <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                <Field label="Agency name" value={details.agency.name} />
                <Field label="Email domain" value={details.agency.email_domain} />
                <Field label="Industry" value={details.agency.industry} />
                <Field label="Company size" value={details.agency.company_size} />
                <Field label="Website" value={details.agency.website} />
                <Field label="Phone" value={details.agency.phone} />
              </div>
              <p className="muted" style={{ fontSize: 11, marginTop: 8 }}>
                Update your branding (name/logo shown throughout the app) under Integrations.
              </p>
            </div>
          )}

          {details.employee_record && (
            <div className="card">
              <div className="section-title" style={{ marginTop: 0 }}>Your employee record</div>
              <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                <Field label="Employee ID" value={details.employee_record.employee_id} />
                <Field label="Department" value={details.employee_record.department} />
                <Field label="Job title" value={details.employee_record.job_title} />
                <Field label="Phone" value={details.employee_record.phone} />
              </div>
              {!details.employee_record.employee_id && (
                <p className="muted" style={{ fontSize: 11, marginTop: 8 }}>
                  Your employee ID and department will be assigned by your admin.
                </p>
              )}
            </div>
          )}

          {details.client_contact && (
            <>
              <div className="card">
                <div className="section-title" style={{ marginTop: 0 }}>Your details</div>
                <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                  <Field label="Your role" value={details.client_contact.job_title} />
                  <Field label="Phone" value={details.client_contact.phone} />
                </div>
              </div>
              <div className="card">
                <div className="section-title" style={{ marginTop: 0 }}>Your company</div>
                <div className="responsive-grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                  <Field label="Company name" value={details.company.name} />
                  <Field label="Website" value={details.company.website} />
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </Shell>
  );
}
