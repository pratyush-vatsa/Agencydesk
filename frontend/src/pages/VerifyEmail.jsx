import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { api } from "../api";
import AuthBrandPanel from "../components/AuthBrandPanel";

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [status, setStatus] = useState("verifying"); // verifying | done | error
  const [error, setError] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setError("This verification link is missing its token - please use the exact link from your email.");
      return;
    }
    api.verifyEmail(token)
      .then(() => {
        setStatus("done");
        setTimeout(() => navigate("/login"), 2200);
      })
      .catch((err) => {
        setStatus("error");
        setError(err.message);
      });
  }, [token]);

  return (
    <div className="login-screen">
      <div className="auth-shell">
        <AuthBrandPanel heading="Verify your email" sub="One quick step to finish setting up your account." />
        <div className="auth-form-panel">
          <div className="auth-form-inner">
            {status === "verifying" && (
              <p className="muted"><span className="spinner"></span>Verifying your email...</p>
            )}
            {status === "done" && (
              <p>Your email is verified. Redirecting you to sign in...</p>
            )}
            {status === "error" && (
              <>
                <div className="error-banner">{error}</div>
                <p className="muted" style={{ marginTop: 16 }}>
                  This link may have already been used, or expired. Go to the login page and use
                  "Resend verification email" to get a fresh one.
                </p>
                <p className="muted" style={{ marginTop: 20, textAlign: "center" }}>
                  <Link to="/login" style={{ color: "var(--teal)", fontWeight: 600 }}>Back to sign in</Link>
                </p>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}