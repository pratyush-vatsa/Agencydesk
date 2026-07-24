import { useEffect, useState } from "react";
import { CreditCard, Check } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Shell from "../components/Shell";

const PLANS = [
  { id: "free", name: "Free", price: "$0", features: ["3 team seats", "Unlimited projects", "Client portal"] },
  { id: "pro", name: "Pro", price: "$49/mo", features: ["25 team seats", "Everything in Free", "Priority support"] },
  { id: "enterprise", name: "Enterprise", price: "Contact us", features: ["Unlimited seats", "Everything in Pro", "Dedicated support"] },
];

export default function Billing() {
  const { session } = useAuth();
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyPlan, setBusyPlan] = useState(null);

  async function load() {
    try {
      setStatus(await api.getBillingStatus(session.access_token));
    } catch (err) { setError(err.message); }
  }
  useEffect(() => { load(); }, []);

  async function upgrade(plan) {
    setBusyPlan(plan);
    setError(""); setNotice("");
    try {
      const res = await api.startCheckout(session.access_token, plan);
      window.location.href = res.checkout_url;
    } catch (err) {
      if (err.message.toLowerCase().includes("not configured")) {
        setNotice(
          "Billing isn't set up on this deployment yet - see the README's Stripe section " +
          "(STRIPE_SECRET_KEY etc. in backend/.env) to enable real checkout. " +
          "Everything else about plans/seat limits already works off the database."
        );
      } else {
        setError(err.message);
      }
    } finally {
      setBusyPlan(null);
    }
  }

  return (
    <Shell accent="amber">
      <div className="top-row">
        <div>
          <h1>Billing</h1>
          <p className="muted" style={{ marginTop: 6 }}>{session.agency_name}</p>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ marginBottom: 20, borderColor: "var(--accent)" }}>{notice}</div>}

      {status && (
        <div className="card" style={{ marginBottom: 28, maxWidth: 480 }}>
          <div className="section-title" style={{ marginTop: 0 }}>Current plan</div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="pill" style={{ fontSize: 13, padding: "5px 12px" }}>{status.plan}</span>
            <span className="muted">{status.seats_used} / {status.seat_limit} seats used</span>
          </div>
          {status.subscription_status && <p className="muted" style={{ marginTop: 8 }}>Subscription: {status.subscription_status}</p>}
        </div>
      )}

      <div className="section-title" style={{ marginTop: 0 }}>Plans</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 16 }}>
        {PLANS.map((p) => (
          <div key={p.id} className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div>
              <div style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: 18 }}>{p.name}</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: "var(--accent-dark)", marginTop: 4 }}>{p.price}</div>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--ink-soft)" }}>
              {p.features.map((f) => (
                <li key={f} style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4, listStyle: "none", marginLeft: -18 }}>
                  <Check size={13} color="var(--teal)" /> {f}
                </li>
              ))}
            </ul>
            {status?.plan === p.id ? (
              <span className="pill" style={{ textAlign: "center" }}>Current plan</span>
            ) : p.id === "free" ? (
              <span className="muted" style={{ fontSize: 12, textAlign: "center" }}>Default plan</span>
            ) : (
              <button className="btn" onClick={() => upgrade(p.id)} disabled={busyPlan === p.id}>
                <CreditCard size={13} /> {busyPlan === p.id ? "Redirecting..." : `Upgrade to ${p.name}`}
              </button>
            )}
          </div>
        ))}
      </div>
    </Shell>
  );
}
