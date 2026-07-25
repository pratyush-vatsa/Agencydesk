import { useEffect, useState } from "react";
import { CreditCard, Check, Receipt, Printer, X } from "lucide-react";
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
  const [receipts, setReceipts] = useState(null);
  const [openReceipt, setOpenReceipt] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyPlan, setBusyPlan] = useState(null);

  async function load(silent = false) {
    try {
      setStatus(await api.getBillingStatus(session.access_token));
      setReceipts(await api.listReceipts(session.access_token));
    } catch (err) { if (!silent) setError(err.message); }
  }
  useEffect(() => {
    load();
    const interval = setInterval(() => load(true), 5000);
    return () => clearInterval(interval);
  }, []);

  async function viewReceipt(id) {
    try {
      setOpenReceipt(await api.getReceipt(session.access_token, id));
    } catch (err) { setError(err.message); }
  }

  function formatCents(cents) {
    return `$${(cents / 100).toFixed(2)}`;
  }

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

      {receipts && receipts.length > 0 && (
        <>
          <div className="section-title"><Receipt size={13} style={{ verticalAlign: -2 }} /> Receipts</div>
          <div style={{ display: "grid", gap: 10, marginBottom: 20 }}>
            {receipts.map((r) => (
              <div key={r.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: 13.5 }}>{r.description}</div>
                  <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
                    {r.receipt_number} · {new Date(r.created_at).toLocaleDateString()} · {formatCents(r.amount_cents)}
                  </div>
                </div>
                <button className="btn secondary" onClick={() => viewReceipt(r.id)}>View</button>
              </div>
            ))}
          </div>
        </>
      )}

      {openReceipt && (
        <div className="modal-backdrop no-print" onClick={() => setOpenReceipt(null)}>
          <style>{`
            @media print {
              body * { visibility: hidden; }
              .printable-receipt, .printable-receipt * { visibility: visible; }
              .printable-receipt { position: absolute; top: 0; left: 0; width: 100%; padding: 40px; }
              .no-print { display: none !important; }
            }
          `}</style>
          <div className="modal" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="top-row no-print" style={{ marginBottom: 8 }}>
              <h2>Receipt</h2>
              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn" onClick={() => window.print()}><Printer size={13} /> Print</button>
                <button className="btn secondary" onClick={() => setOpenReceipt(null)}><X size={14} /> Close</button>
              </div>
            </div>

            <div className="printable-receipt">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 24 }}>
                <div>
                  <div style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: 20 }}>{openReceipt.agency_name}</div>
                  {openReceipt.agency_website && <div className="muted" style={{ fontSize: 12 }}>{openReceipt.agency_website}</div>}
                  {openReceipt.agency_industry && <div className="muted" style={{ fontSize: 12 }}>{openReceipt.agency_industry}</div>}
                </div>
                <div style={{ textAlign: "right" }}>
                  <div className="muted" style={{ fontSize: 12 }}>Receipt</div>
                  <div style={{ fontWeight: 700 }}>{openReceipt.receipt_number}</div>
                  <div className="muted" style={{ fontSize: 12 }}>{new Date(openReceipt.created_at).toLocaleDateString()}</div>
                </div>
              </div>

              <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: 20 }}>
                <thead>
                  <tr style={{ borderBottom: "2px solid var(--line)", textAlign: "left" }}>
                    <th style={{ padding: "8px 0", fontSize: 12 }}>Description</th>
                    <th style={{ padding: "8px 0", fontSize: 12 }}>Plan</th>
                    <th style={{ padding: "8px 0", fontSize: 12, textAlign: "right" }}>Amount</th>
                  </tr>
                </thead>
                <tbody>
                  <tr style={{ borderBottom: "1px solid var(--line)" }}>
                    <td style={{ padding: "10px 0", fontSize: 13 }}>{openReceipt.description}</td>
                    <td style={{ padding: "10px 0", fontSize: 13 }}>{openReceipt.plan}</td>
                    <td style={{ padding: "10px 0", fontSize: 13, textAlign: "right" }}>{formatCents(openReceipt.amount_cents)}</td>
                  </tr>
                </tbody>
              </table>

              <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 20 }}>
                <div style={{ textAlign: "right" }}>
                  <div className="muted" style={{ fontSize: 12 }}>Total</div>
                  <div style={{ fontSize: 20, fontWeight: 700 }}>{formatCents(openReceipt.amount_cents)} {openReceipt.currency?.toUpperCase()}</div>
                </div>
              </div>

              <p className="muted" style={{ fontSize: 11 }}>
                {openReceipt.source === "manual_override" && "Issued by a platform administrator."}
                {openReceipt.source === "webhook" && "Confirmed via Stripe."}
                {openReceipt.source === "checkout" && "Confirmed via checkout."}
                {openReceipt.created_by_name && ` · Processed by ${openReceipt.created_by_name}`}
              </p>
            </div>
          </div>
        </div>
      )}
    </Shell>
  );
}
