import { ShieldCheck, Users2, Clock3, FolderKanban } from "lucide-react";
import Logo from "./Logo";

const FEATURES = [
  { icon: <ShieldCheck size={15} />, text: "Every agency's data is fully isolated - by design, not by hope." },
  { icon: <Users2 size={15} />, text: "Clients get their own portal, seeing only what you choose to share." },
  { icon: <Clock3 size={15} />, text: "Time tracking, file approvals, and dashboards built in from day one." },
  { icon: <FolderKanban size={15} />, text: "One place for every project, across every client you run." },
];

export default function AuthBrandPanel({ heading, sub }) {
  const words = heading.trim().split(" ");
  const lastWord = words.pop();
  const restOfHeading = words.join(" ");

  return (
    <div className="auth-brand-panel">
      <div className="decor-shape decor-1" />
      <div className="decor-shape decor-2" />
      <div className="decor-shape decor-3" />
      <div className="brand-beams" aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
      <div className="brand-top">
        <div className="wordmark"><Logo size={26} /> AgencyDesk</div>
        <h1>{restOfHeading}{restOfHeading && " "}<span className="headline-accent">{lastWord}</span></h1>
        <p className="tagline">{sub}</p>
      </div>
      <div className="auth-feature-list">
        {FEATURES.map((f, i) => (
          <div className="feature" key={i}>
            <div className="feature-icon">{f.icon}</div>
            <div style={{ paddingTop: 5 }}>{f.text}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
