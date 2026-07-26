import { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import { useAuth } from "../AuthContext";
import { api } from "../api";

// Matches the exact same status colors used everywhere else in the app
// (the kanban board's status pills) - the same task status should never
// look different depending on which view you're looking at it from.
const STATUS_COLORS = {
  todo: "var(--slate)",
  in_progress: "var(--gold)",
  in_review: "var(--accent-hover)",
  done: "var(--teal)",
};

const BOX_W = 180;
const BOX_H = 56;
const COL_GAP = 90;
const ROW_GAP = 28;
const PADDING = 40;

function layoutGraph(tasks, edges) {
  const dependsOn = {};
  const dependents = {};
  const parentOf = {};
  tasks.forEach((t) => {
    dependsOn[t.id] = [];
    dependents[t.id] = [];
    if (t.parent_task_id) parentOf[t.id] = t.parent_task_id;
  });
  edges.forEach((e) => {
    if (dependsOn[e.task_id]) dependsOn[e.task_id].push(e.depends_on_task_id);
    if (dependents[e.depends_on_task_id]) dependents[e.depends_on_task_id].push(e.task_id);
  });

  const level = {};
  function computeLevel(id, seen) {
    if (level[id] !== undefined) return level[id];
    if (seen.has(id)) return 0;
    seen.add(id);
    const deps = dependsOn[id] || [];
    const depLevel = deps.length === 0 ? 0 : 1 + Math.max(...deps.map((d) => computeLevel(d, seen)));
    // A subtask always sits at least one column right of its parent,
    // recursively - a subtask-of-a-subtask nests one further right again -
    // in addition to whatever its own dependency chain would otherwise
    // place it at, whichever pushes it further right wins.
    const parentId = parentOf[id];
    const parentLevel = parentId ? 1 + computeLevel(parentId, seen) : 0;
    const lvl = Math.max(depLevel, parentLevel);
    level[id] = lvl;
    return lvl;
  }
  tasks.forEach((t) => computeLevel(t.id, new Set()));

  const columns = {};
  tasks.forEach((t) => {
    const lvl = level[t.id];
    if (!columns[lvl]) columns[lvl] = [];
    columns[lvl].push(t);
  });

  const positions = {};
  Object.entries(columns).forEach(([lvl, colTasks]) => {
    colTasks.forEach((t, i) => {
      positions[t.id] = {
        x: PADDING + Number(lvl) * (BOX_W + COL_GAP),
        y: PADDING + i * (BOX_H + ROW_GAP),
      };
    });
  });

  const maxCol = Math.max(1, ...Object.values(columns).map((c) => c.length));
  const width = PADDING * 2 + (Object.keys(columns).length || 1) * (BOX_W + COL_GAP) - COL_GAP;
  const height = PADDING * 2 + maxCol * (BOX_H + ROW_GAP) - ROW_GAP;

  return { positions, width: Math.max(width, 400), height: Math.max(height, 200) };
}

export default function DependencyFlowchart({ projectId, onClose }) {
  const { session } = useAuth();
  const [graph, setGraph] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getDependencyGraph(session.access_token, projectId).then(setGraph).catch((err) => setError(err.message));
  }, [projectId]);

  const layout = useMemo(() => {
    if (!graph) return null;
    return layoutGraph(graph.tasks, graph.edges);
  }, [graph]);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" style={{ width: "min(90vw, 900px)", maxWidth: "none" }} onClick={(e) => e.stopPropagation()}>
        <div className="top-row" style={{ marginBottom: 8 }}>
          <h2>Dependency flowchart</h2>
          <button className="btn secondary" onClick={onClose}><X size={14} /> Close</button>
        </div>
        {error && <div className="error-banner">{error}</div>}

        {!graph && !error && <p className="muted"><span className="spinner"></span>Loading...</p>}

        {graph && graph.tasks.length === 0 && <p className="muted">No tasks in this project yet.</p>}

        {graph && layout && graph.tasks.length > 0 && (
          <div style={{ overflow: "auto", border: "1px solid var(--line)", borderRadius: 8, background: "var(--bg-elevated)" }}>
            <svg width={layout.width} height={layout.height}>
              <defs>
                <marker id="arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                  <path d="M0,0 L8,4 L0,8 Z" fill="var(--ink-soft)" />
                </marker>
                <marker id="subtask-arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                  <path d="M0,0 L8,4 L0,8 Z" fill="var(--accent-hover)" />
                </marker>
              </defs>

              {graph.edges.map((e, i) => {
                const from = layout.positions[e.depends_on_task_id];
                const to = layout.positions[e.task_id];
                if (!from || !to) return null;
                const x1 = from.x + BOX_W, y1 = from.y + BOX_H / 2;
                const x2 = to.x, y2 = to.y + BOX_H / 2;
                const midX = (x1 + x2) / 2;
                return (
                  <path key={`dep-${i}`}
                        d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                        fill="none" stroke="var(--ink-soft)" strokeWidth="1.5" markerEnd="url(#arrowhead)" />
                );
              })}

              {graph.tasks.filter((t) => t.parent_task_id).map((t) => {
                const from = layout.positions[t.id];       // starts at the subtask
                const to = layout.positions[t.parent_task_id]; // ends at, and points at, the parent
                if (!from || !to) return null;
                const x1 = from.x, y1 = from.y + BOX_H / 2;
                const x2 = to.x + BOX_W, y2 = to.y + BOX_H / 2;
                const midX = (x1 + x2) / 2;
                return (
                  <path key={`subtask-${t.id}`}
                        d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                        fill="none" stroke="var(--accent-hover)" strokeWidth="2" strokeDasharray="4 3"
                        markerEnd="url(#subtask-arrowhead)" />
                );
              })}

              {graph.tasks.map((t) => {
                const pos = layout.positions[t.id];
                if (!pos) return null;
                return (
                  <g key={t.id} transform={`translate(${pos.x}, ${pos.y})`}>
                    <rect width={BOX_W} height={BOX_H} rx="8" fill="var(--surface-2)"
                          stroke={STATUS_COLORS[t.status] || "var(--slate)"} strokeWidth="2" />
                    <rect width="6" height={BOX_H} rx="3" fill={STATUS_COLORS[t.status] || "var(--slate)"} />
                    <text x="16" y="22" fontSize="12.5" fontWeight="600" fill="var(--ink)">
                      {t.title.length > 22 ? t.title.slice(0, 21) + "…" : t.title}
                    </text>
                    <text x="16" y="40" fontSize="10.5" fill="var(--ink-soft)">
                      {t.status.replace("_", " ")}{t.due_date ? ` · due ${t.due_date}` : ""}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        )}

        <div style={{ display: "flex", gap: 14, marginTop: 14, flexWrap: "wrap" }}>
          {Object.entries(STATUS_COLORS).map(([status, color]) => (
            <span key={status} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
              <span style={{ width: 10, height: 10, borderRadius: 3, background: color, display: "inline-block" }} />
              {status.replace("_", " ")}
            </span>
          ))}
        </div>
        <p className="muted" style={{ fontSize: 11.5, marginTop: 8 }}>
          Solid arrows point from a task to whatever depends on it. Dashed purple lines connect a subtask
          to its parent task (and a subtask's own subtask nests one column further right again).
        </p>
      </div>
    </div>
  );
}
