# AgencyDesk — Next Batch Roadmap

Structure only, nothing built yet. Each item lists what's already true in the
codebase (verified, not assumed), the actual remaining sub-parts, and any
open design question worth deciding before or during implementation. Use
this to say "build 3a" or "what's left on 2" and I'll work from here.

---

## 1. Timeline / Gantt view

**Correction to the original assignment-era assumption**: the two schema
prerequisites listed (`Task.start_date`, `TaskDependency`) **already exist**
— both were built in a later round (project dates + task dependencies +
the flowchart view). So this is no longer a data-model task at all. It's
purely:

| Sub-part | Status |
|---|---|
| Data model (`start_date`, `due_date`, `TaskDependency`) | ✅ Already exists |
| Backend endpoint to serve a project's tasks with dates+dependencies in Gantt-friendly shape | ⚠️ Partially covered — `GET /projects/{id}/dependency-graph` already returns exactly this data (tasks with start/due dates + edges); may not need a NEW endpoint at all, just confirm the existing one is sufficient |
| Frontend Gantt component (day/week/month grid, bars positioned by date, dependency lines) | ❌ Not built |
| Drag-to-resize bars (changes start/due date on drop) | ❌ Not built — separate decision: read-only view vs. editable |
| Access control (client sees only client-visible tasks' bars) | ✅ No new logic needed — same visibility filter every task list already applies |

**Open decisions before building:**
- Read-only Gantt (simpler, safer) vs. drag-to-resize editable (more useful, more edge cases — e.g. does dragging a task past a dependency's due date re-trigger the existing dependency-gate check?)
- Library vs. hand-rolled CSS grid — hand-rolled is more consistent with how the dependency flowchart was built (no new dependency added to the project), but a real library (`frappe-gantt` is the lightest) saves real time on date-grid math and is worth it specifically for drag-to-resize
- Day/week/month zoom levels — start with one fixed zoom (e.g. week) or build the zoom control from day one?

**Suggested slice if you want to start small**: read-only, week-view, no drag — reuses the existing dependency-graph endpoint almost as-is, and is a genuinely small addition given the prerequisites are done.

---

## 2. Full CRM (leads, deals, contracts)

This is a real, separate domain — the biggest single item on this list.
Nothing here exists yet. Breaking it into independently-buildable slices:

### 2a. Leads
| Sub-part | Status |
|---|---|
| `Lead` model (name, company, source, status) | ❌ Not built |
| CRUD endpoints + list/detail UI | ❌ Not built |
| Role scoping: does agency_member see the whole pipeline or only assigned leads? | ❓ **Open question — needs your decision before building.** Your own instinct (reuse the `ProjectAssignment` pattern) is the right shape: a `LeadAssignment` table, same visibility rule as projects |

### 2b. Deals (the pipeline)
| Sub-part | Status |
|---|---|
| `Deal` model (linked to a Lead, stage, value, expected close date) | ❌ Not built |
| Kanban-style pipeline view (stage columns, drag between stages) | ❌ Not built |
| Stage-change notifications (reusing the existing notification trigger-matrix pattern) | ❌ Not built, but architecturally trivial given the pattern already exists |

### 2c. Contracts + conversion to Client
| Sub-part | Status |
|---|---|
| `Contract` model (signed date, value, renewal date, linked file) | ❌ Not built |
| Deal → Client conversion flow | ❌ Not built |
| `Client.converted_from_lead_id` (preserve sales history without polluting client-facing side) | ❓ **Open design question, but you've already made the call** — link, don't migrate. Worth confirming this is still your preference once we're actually building it, in case seeing the real UI changes your mind |
| Linked file upload for the signed contract | ❌ Not built — but reuses the exact file-storage pattern already used for task files/chat attachments/logos, so no new pattern needed |

### 2d. Activity log per lead/deal
| Sub-part | Status |
|---|---|
| Structured timeline (calls, emails, notes, stage changes as one ordered feed) | ❌ Not built, but you correctly identified this reuses the `ClientLogEntry` pattern almost exactly — same shape, different owning entity |

**Suggested build order if/when you greenlight this**: 2a (Leads) → 2b (Deals/pipeline) → 2d (Activity log, since it's needed to make 2a/2b actually useful) → 2c (Contracts/conversion, since it depends on a Deal existing first).

---

## 3. The nine smaller items

Grouped by how much they touch existing patterns vs. need something new.

### Extends an existing pattern directly (lower effort)
| Feature | What it reuses |
|---|---|
| **Invoice generation from logged hours** | `BillingReceipt` model/pattern already built (receipt numbers, printable view) — an invoice is the same shape, generated from `TimeEntry` rows instead of a plan change |
| **Audit log export** | The notification system already logs "who did what, when" as a side effect of nearly every action — this is largely surfacing/exporting data that's structurally already being captured, not inventing new tracking |

### Genuinely new but narrow in scope
| Feature | Scope note |
|---|---|
| **Public shared link for a task/file (no login)** | Needs a new token-based public route (no session) — the one feature on this list that touches auth/security surface directly, so worth being careful with (must never leak internal-only content through a public link — same visibility discipline, applied to an unauthenticated path for the first time) |
| **Client satisfaction surveys / NPS** | New model (survey sent, response, score) + a trigger point (e.g. on project completion) — reuses the notification pattern for "send the survey," genuinely new for the response/scoring side |
| **Notification preferences (digest/opt-out)** | New per-user settings table + a digest-batching background job (similar shape to the existing reminder loops) — the opt-out part is simple, the "digest" part means batching notifications instead of sending immediately, which touches the existing real-time notification dispatch path |
| **Agency-wide activity feed** | Mostly a new read view over data that already exists (tasks/comments/projects already fire notifications) — likely the least new backend logic of the "new" items, mostly a feed UI |

### Larger surface area (touches most of the frontend)
| Feature | Scope note |
|---|---|
| **Global search** | Needs a real search backend (likely Postgres full-text search to start, no new infra) across tasks/projects/clients/comments, respecting the exact same visibility rules as every existing list endpoint — the tricky part is making sure search results are filtered by visibility, not just search the data and forget it |
| **Dark mode** | Zero backend work, but touches the CSS/design tokens across every single page — mechanically simple per-component, just a lot of surface area to get consistent |

### Explicitly out of scope, not on the list to build
| Item | Why it's different |
|---|---|
| **QuickBooks/Xero/Stripe for collecting client payment** | This is a different integration from the SaaS's own subscription billing (Stripe is already used for that). Real scope: OAuth to a client's own accounting software, syncing invoices/payments both ways — genuinely the largest single integration on this list, larger than most of the CRM. Flagging it here so it's not forgotten, but I'd suggest treating it as its own future decision, not bundled with "the nine smaller items." |

---

## How to use this

Reference an item by its number/letter (e.g. "build 1", "start on 2a", "do the audit log export") and I'll work from exactly this scope — flagging if reality turns out to differ from what's written here, the same way I just corrected the Gantt prerequisites before writing this.
