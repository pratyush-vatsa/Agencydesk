# AgencyDesk

[![License: MIT](https://img.shields.io/badge/License-MIT-0E7C5A.svg)](./LICENSE)

A multi-tenant client & project management platform for agency-client work.
One deployment, many agencies; each agency manages its own clients, projects,
and invites clients into a portal scoped to only their own work.

What started as a take-home assignment has grown into a fuller, sellable-SaaS
shape: self-serve signup, billing, a real richer workflow (dependencies,
templates, timers, approvals, recurring tasks), and integrations (Slack,
Zapier/Make webhooks, a public API, Google Calendar). All of that is layered
on top of the original tenant-isolation design without changing it.

Stack: **FastAPI + SQLAlchemy + Alembic + PostgreSQL** (backend), **React +
Vite** (frontend).

See [`DESIGN.md`](./DESIGN.md) for the write-up on tenant isolation, the
identity model, and the edge cases this was built around.

## Table of contents

- [Live demo](#live-demo)
- [Architecture](#architecture)
- [Setup](#setup-should-take-under-10-minutes)
- [Troubleshooting](#troubleshooting)
- [Manually verifying the two hardest-to-see edge cases](#manually-verifying-the-two-hardest-to-see-edge-cases)
- [Testing the invite flow](#testing-the-invite-flow)
- [Turning this into a sellable SaaS](#turning-this-into-a-sellable-saas)
- [Richer workflow features](#richer-workflow-features)
- [Integrations](#integrations)
- [Team collaboration & agency identity](#team-collaboration--agency-identity)
- [Notes on a few implementation details](#notes-on-a-few-implementation-details)
- [What's implemented vs. out of scope](#whats-implemented-vs-out-of-scope)
- [Repo layout](#repo-layout)
- [Contributing](#contributing)
- [License](#license)

## Live demo

**[theagencydesk.com](https://www.theagencydesk.com/)**

## Architecture

```mermaid
flowchart TD
    A["User signs in<br/>(any of 4 roles)"] --> B{"Which role?"}
    B -->|Superadmin| C1["Platform overview:<br/>every agency, suspend/delete,<br/>plan overrides"]
    B -->|Agency Admin| C2["Full agency control:<br/>team, billing, clients, integrations"]
    B -->|Agency Member| C3["Assigned projects, tasks,<br/>chat, time tracking"]
    B -->|Client| C4["Only explicitly shared<br/>projects/tasks, client portal"]
    C1 --> D["React + Vite frontend<br/>(role-aware routing)"]
    C2 --> D
    C3 --> D
    C4 --> D
    D --> E["FastAPI backend"]
    E --> F{"Role + agency<br/>membership check"}
    F -->|Authorized| G["Query executed,<br/>scoped to agency_id"]
    F -->|Not authorized| H["403 rejected<br/>(server-side, not just hidden UI)"]
    G --> I["PostgreSQL<br/>(Alembic-migrated)"]
    G --> J["External integrations:<br/>Stripe, Google Calendar,<br/>Slack, Resend, Cloudflare"]
    I --> K["Response sent back<br/>to frontend"]
    J --> K
    K --> A
    E --- L["Background jobs:<br/>recurring task generation,<br/>deadline reminders,<br/>Stripe webhook events"]
    M["179 automated tests"] --- E
```

## Setup (should take under 10 minutes)

### 0. Prerequisites
- Docker Desktop (https://www.docker.com/products/docker-desktop/) — this gets you Postgres with zero manual setup, no local install or config needed
- Python 3.11+
- Node 18+

### 1. Database (via Docker)

Open Docker Desktop once and leave it running in the background (you don't
type into it - it's just the engine). Then, from a normal terminal, in the
root of this repo:

```bash
docker compose up -d
```

That's it. This starts Postgres on `localhost:5432` (user `postgres`,
password `postgres`) and automatically creates both `agencydesk` and
`agencydesk_test` databases the first time it runs - nothing else to
configure. `docker compose down` stops it; `docker compose down -v` wipes
the data and starts fresh next time.

If you already have Postgres running locally and would rather use that
instead of Docker, just `createdb agencydesk` and `createdb agencydesk_test`
and skip this step - everything below points at
`postgresql://postgres:postgres@localhost/agencydesk` either way.

### 2. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# defaults to postgresql://postgres:postgres@localhost/agencydesk - override
# with DATABASE_URL if your local Postgres user/password differ
alembic upgrade head
python seed.py
uvicorn app.main:app --reload --port 8000
```

The API is now at `http://localhost:8000` (docs at `/docs`).

**Notice there's no `.env` file anywhere in these steps - that's intentional,
not an oversight.** Every setting has a working default built into the code
itself (database connection, secret key, etc.), so the app runs completely
normally with zero `.env` file at all. You only ever need to create one -
by running `cp .env.example .env` - the moment you want one of the
*optional* real integrations instead of its built-in fallback: real invite
emails (see "Testing the invite flow" below), real Stripe billing, or real
Google Calendar sync. Skip all of that entirely for now if you just want to
run and explore the app; every one of those sections is clearly optional
and can be added later without redoing anything above.

Seed script prints the accounts it creates, along with a freshly generated
password each time you run it (set `SEED_PASSWORD` in your own environment
if you want a fixed one for repeated testing). The interesting ones:

| Email | What it is |
|---|---|
| `admin@pixelco.dev` | agency_admin at **Pixel & Co** |
| `dev@pixelco.dev` | agency_member at **Pixel & Co**, assigned to its one project |
| `admin@northwind.dev` | agency_admin at **Northwind Digital** |
| `dev@northwind.dev` | agency_member at **Northwind Digital** |
| `jordan@sharedcontact.dev` | **client contact in both agencies** at once (the "one person, two agencies" case) — logging in shows a context picker |
| `operator@agencydesk.dev` | **platform superadmin** — has no agency of its own, so logging in drops you straight into the platform admin dashboard |

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. By default it talks to the backend at
`http://localhost:8000`; override with a `.env` containing
`VITE_API_URL=http://your-backend-host:8000` if needed.

### 4. Running the tests

```bash
cd backend
source venv/bin/activate
DATABASE_URL=postgresql://postgres:postgres@localhost/agencydesk_test pytest tests/ -v
```

**98 tests**, organized by feature area:

- `test_tenant_isolation.py` — cross-tenant reads/writes always 404, never leak via list endpoints
- `test_client_visibility.py` — internal content is blocked on every path (list, direct fetch, comments, files, dashboard aggregation), and client-authored comments can't be smuggled in as internal
- `test_identity.py` — one email, two agencies, two different roles, one login
- `test_invites.py` — resending an invite reuses the row instead of duplicating it; accepting the same invite twice is rejected the second time; accepting a second agency's invite reuses an existing identity; a wrong password on an existing account is rejected (not silently logged in); a fully-dormant identity can fully reset via a new invite
- `test_member_removal.py` — unassigning/removing a team member auto-clears their task assignments with an audit trail, a removed member loses access, standby keeps login while clearing assignments, role changes work and can't be used to self-demote, and a role/status change actually takes effect via session refresh (not baked into a stale token) — including for a superadmin using their own agency session
- `test_bonus_features.py` — notifications never leak across agencies even for a person with staff access in two of them; the full send-form → client-submits → admin-reviews → project-created lifecycle; strict per-conversation chat separation (General vs. a specific project never bleed together) and conversation-labeled notifications
- `test_saas_features.py` — self-serve signup (+ ToS requirement, duplicate-email rejection), password reset (generic anti-enumeration response, single-use token), email verification, 2FA setup/enable/login-challenge/disable, platform superadmin (agency list/suspend/unsuspend/detail/manual plan override, and the one-click dual-role path), seat-limit enforcement, account export/deletion (PII scrubbed, login permanently blocked)
- `test_richer_workflow.py` — task dependency cycle detection (direct and multi-hop) and cross-project rejection, subtask creation and deletion (including refusing to delete a task with subtasks), project template instantiation contents and dependency-structure recreation, project start/due dates visible to clients with due-date-change notifications, the dependency-gate rule (can't start a task before what it depends on is due, correctly permissive once the date passes or when there's no due date to gate on), real timer auto-stop behavior, time entry approval (including "can't approve your own time"), recurring-task validation, Slack/webhook/API-key/calendar/standup basics

## Troubleshooting

- **"Cannot connect to the Docker daemon"** when running `docker compose up`
  → Docker Desktop isn't running yet. Open the app, wait for it to say
  "running" (whale icon steady, not animating), then retry.
- **"connection refused" from `alembic`/`python seed.py`/`uvicorn`** → the
  database container isn't ready yet. Run `docker compose ps` and confirm
  `db` shows `healthy`; if you just ran `docker compose up -d`, give it a
  few seconds.
- **Port 5432 already in use** → something else on your machine (maybe a
  prior Postgres install) is already using that port. Change `"5432:5432"`
  to e.g. `"5433:5432"` in `docker-compose.yml`, and add `?port=5433` /
  update `DATABASE_URL` to match (`postgresql://postgres:postgres@localhost:5433/agencydesk`).
- **Want to start the database over from scratch** → `docker compose down -v`
  deletes all data; `docker compose up -d` recreates both databases fresh.

## Manually verifying the two hardest-to-see edge cases

The automated tests prove these, but here's how to see them yourself in the
running app:

**Cross-tenant access (Tenant A can't read Tenant B's data, even by
guessing an ID):**
1. Sign in as `admin@pixelco.dev`, open its one project, copy the project id
   out of the URL bar (e.g. `/projects/<id>`).
2. Sign out, sign in as `admin@northwind.dev` (a different agency).
3. Paste `http://localhost:5173/projects/<pixel's-project-id>` into the URL
   bar directly. You'll get redirected/blocked - open the Network tab and
   you'll see the API returned a plain `404`, not a `403` or any data. Tenant
   A's project simply doesn't exist as far as Tenant B is concerned.
4. Same thing works against `/docs` (Swagger UI) directly: call
   `GET /projects/{id}` with Northwind's token and Pixel's project id - `404`.

**Internal content never leaking to clients:**
1. Sign in as `admin@pixelco.dev`, open "Acme Website Redesign," open the
   internal-only task ("Fix client's broken DNS"), and post an **internal**
   comment on a *client-visible* task too (e.g. the homepage task) using the
   visibility dropdown next to the comment box.
2. Sign out, sign in as `jordan@sharedcontact.dev`, pick the Pixel & Co /
   Acme Retail context.
3. The internal-only task is simply not in the list at all. Open the
   client-visible task that now has both an internal and a client-visible
   comment on it - only the client-visible one shows up. Comment author
   names are also masked for the client - they'll see "Agency team," never
   the actual staff member's name, even though staff always see everyone's
   real name (including the client's).
4. Check the dashboard stat row on both logins side by side - the client's
   task counts and hours are smaller, because internal tasks/hours are
   excluded from the aggregation too, not just the task list.

## Testing the invite flow

There are two ways to test invites, and you don't need to choose - Option 1
always works with zero setup; Option 2 is worth doing once so you can see a
real email arrive.

### Option 1: Paste the link directly (no setup needed)

1. Sign in as an admin (`admin@pixelco.dev`, password from your `seed.py` output) and go to
   **Clients & invites**.
2. Send an invite to any email address you like - it doesn't need to be
   real, since nothing gets sent unless SMTP is configured (see Option 2).
3. The invite immediately appears under **Pending invites** with its full
   URL shown right there, e.g.:
   ```
   http://localhost:5173/accept-invite?token=7568e7eae37145f3909099c487ae1c99
   ```
4. Copy that whole URL and paste it into your browser (a new tab, or an
   incognito window if you want to simulate "a different person" while
   staying logged in as the admin elsewhere).
5. Fill in a name and password on the page that loads - this creates the
   account for real, and drops you straight into the app as that new user.
6. Back on the admin's **Clients & invites** page, that invite disappears
   from "Pending" automatically within a few seconds (it polls in the
   background) - no manual refresh needed.

This is the fastest way to test the whole invite → accept → login lifecycle
and is exactly what the automated tests do under the hood.

### Option 2: Real emails via Mailtrap (optional, for seeing an actual email)

If you want to see the invite arrive as an actual email instead of copying
a link:

1. Sign up free at [mailtrap.io](https://mailtrap.io) and go to **Email
   Testing** (not "Email Sending" - that one asks you to verify a domain,
   which you don't need here). Mailtrap creates a default sandbox inbox for
   you automatically.
2. Open that inbox → **SMTP Settings** tab. Copy the host, port, username,
   and password shown there - these are auto-generated per-inbox
   credentials, not your Mailtrap account login.
3. In `backend/`, copy the example env file if you haven't already:
   ```bash
   cp .env.example .env
   ```
4. Open `backend/.env` and fill in the Mailtrap section:
   ```bash
   SMTP_HOST=sandbox.smtp.mailtrap.io
   SMTP_PORT=2525
   SMTP_USER=your_mailtrap_username
   SMTP_PASSWORD=your_mailtrap_password
   FROM_EMAIL=invites@agencydesk.local
   FROM_NAME=AgencyDesk
   APP_BASE_URL=http://localhost:5173
   ```
5. Restart the backend (`Ctrl+C` then re-run `uvicorn app.main:app --reload
   --port 8000`) so it picks up the new `.env` values.
6. Send an invite from **Clients & invites** as before. This time, instead
   of (or in addition to) the link in the UI, open your Mailtrap sandbox
   inbox in your browser - the email will be sitting there, styled with a
   header banner and an "Accept invite" button, exactly as a real invitee
   would see it. Click the button (or copy the link) from inside Mailtrap
   to accept it.

Mailtrap intercepts everything - nothing ever reaches a real inbox, so
there's no risk of spamming anyone while testing. If you want an invite to
land in an actual real-world inbox (e.g. your own Gmail) instead, use the
Gmail section further down in `backend/.env.example` with an [App
Password](https://myaccount.google.com/apppasswords) - just know that one
does send real email. This same SMTP config is also what sends password
reset and email verification links once you set it up.

## Turning this into a sellable SaaS

Everything in this section was added on top of the original assignment to
close the gap between "take-home demo" and "something you could actually
launch." All of it works with **zero configuration** - the paid/external
pieces (Stripe, Google Calendar) gracefully report "not configured" instead
of crashing anything.

### Self-serve signup, password reset, email verification, ToS, 2FA

These need no setup at all beyond what you already did above:

- **Sign up a brand-new agency**: go to `/signup` from the login page -
  creates a real `Agency` + you as its first `agency_admin`, no seed script
  involved.
- **Forgot password**: `/forgot-password` → `/reset-password?token=...` -
  without SMTP configured (see "Testing the invite flow" above), the reset
  link is only logged server-side; configure Mailtrap the same way to see
  it as a real email.
- **Email verification**: sent automatically on signup; same SMTP
  dependency as above to see the actual email, otherwise check the backend
  console output for the link.
- **2FA**: Security settings page → Set up 2FA → scan the real QR code with
  Google Authenticator/Authy/1Password, or type the secret in manually.
  Once enabled, logging in will ask for a 6-digit code.
- **Terms of Service / Privacy Policy** (`/terms`, `/privacy`): real
  written content, clearly marked as a placeholder that would need actual
  legal review before a real launch.

### Platform admin (the "you, the SaaS operator" view)

Locally, sign in as `operator@agencydesk.dev` (password from your
`seed.py` output) - since it has no agency of its own, you land straight
in the platform dashboard: every agency's plan/seats/clients/projects,
suspend/unsuspend (a suspended agency's users immediately lose the
ability to select that context), per-agency detail (staff/clients/
projects), and a manual plan/seat-limit override for support gestures or
before Stripe is configured.

There's deliberately **no API to grant superadmin** - only a script, run
with direct database access. That account only exists locally, though -
in production there's no seeded operator account at all (correctly,
since production never runs `seed.py`), so you grant yourself superadmin
on a real account instead:

**Locally:**
```bash
cd backend
source venv/bin/activate
python make_superadmin.py someone@example.com          # grant
python make_superadmin.py someone@example.com --revoke # revoke
```

**In production** (e.g. Northflank, or any host running the container):
1. Sign up for a real account first, through the actual app, the same
   way any agency admin would
2. Open a shell into the running backend container (on Northflank:
   your service → **Shell** tab; on most other hosts, look for an
   "exec into container" or "SSH console" option)
3. Run the exact same script from inside that shell:
   ```bash
   python make_superadmin.py your-real-email@example.com
   ```
4. Log back into the app with that account - the "Platform Admin" link
   should now appear in the sidebar

If a user is a superadmin **and** an ordinary `agency_admin` somewhere,
they'll see a "Platform Admin" link in the sidebar to jump into platform
mode without a separate login.

### Billing (Stripe) — completely free to set up and test

Stripe's test mode never touches real money and needs no credit card to use.

1. **Create an account** at [stripe.com](https://stripe.com) - no card
   needed for test mode.
2. Make sure the dashboard's mode toggle (top of the page) is on **Test
   mode**.
3. **Get your secret key**: Dashboard → Developers → API keys → copy the
   key starting with `sk_test_...`.
4. **Create two products with prices**: Dashboard → Product catalog → Add
   product → name it "Pro", give it a recurring price (any amount - it's
   fake test-mode money) → save. Repeat for "Enterprise". Click into each
   price row (not just the product) to see its ID, starting with
   `price_...`.
   - If you'd rather leave "Enterprise" as a real sales conversation
     instead of self-serve checkout, just don't set
     `STRIPE_PRICE_ENTERPRISE` at all - clicking upgrade will show a
     graceful "not configured for this plan" message instead of a real
     checkout, which is arguably more honest than a fake self-serve price
     for a "Contact us" tier anyway.
5. **Get a webhook signing secret** (no public URL needed for local dev):
   install the [Stripe CLI](https://github.com/stripe/stripe-cli/releases)
   (`brew install stripe/stripe-cli/stripe` on Mac), then:
   ```bash
   stripe login
   stripe listen --forward-to localhost:8000/billing/webhook
   ```
   This prints a `whsec_...` secret - **leave this command running** in
   its own terminal tab the whole time you're testing checkout; it's what
   actually delivers Stripe's events to your app. It doesn't matter what
   folder you run it from - it's a standalone tool, not part of this repo.
6. Fill in `backend/.env`:
   ```bash
   STRIPE_SECRET_KEY=sk_test_...
   STRIPE_WEBHOOK_SECRET=whsec_...
   STRIPE_PRICE_PRO=price_...
   STRIPE_PRICE_ENTERPRISE=price_...
   ```
   Restart the backend.
7. **Test a checkout**: Billing page → Upgrade to Pro → use Stripe's
   official test card `4242 4242 4242 4242`, any future expiry, any CVC.
   Use `4000 0000 0000 0002` to simulate a declined card instead.

Without any of this configured, seat limits still work off the database
directly (`Agency.seat_limit`), and the Billing page shows plan/usage
correctly - you just can't run a real checkout until the above is set up.

### Account export / deletion

Available to any signed-in user (not just admins), from the Security
settings page - "Export my data" downloads a JSON file of everything
you've personally authored (comments, logged time, uploaded files); the
Delete account section requires re-entering your password plus typing
"DELETE" to confirm (this can't be undone), then scrubs your name/email/
password and permanently blocks future login, without breaking historical
comments/time entries other people can still see (they show as authored by
"Deleted User" instead).

## Richer workflow features

All of these need zero configuration - they're pure additions to the core
task/project model.

- **Projects have a start date and an expected due date**, both fully
  visible to the client (no internal/client-visible split at the project
  level, unlike tasks) - set them when creating a project, or edit them
  later from the project board ("Edit dates"). Changing the expected due
  date notifies everyone with access to the project - admins, every
  assigned staff member, and every client contact - not just a silent
  number update.
- **Tasks have both a start date and a due date** now, not just a due
  date - set either when creating/editing a task.
- **Task dependencies & subtasks**: open any task → Dependencies section to
  mark it blocked by another task in the same project (rejects circular
  and cross-project dependencies), or the Subtasks section to break it into
  smaller pieces - subtasks render visually nested under their parent, with
  a delete button per subtask (a task can't be deleted while it still has
  subtasks of its own, to avoid silently orphaning them). Any staff member
  can see the whole picture at once via the project board's "Flowchart"
  button - a real diagram of every task and dependency arrow in the
  project, laid out left-to-right by how deep each task sits in the
  dependency chain, color-coded by status.
- **A dependent task genuinely can't be started until what it depends on
  is due**: trying to move a task out of "To do" is rejected with a clear
  error if any task it depends on hasn't reached its own due date yet. A
  blocking task with no due date at all imposes no date constraint. This
  is enforced server-side, not just a UI suggestion.
- **Project templates**: every agency starts with ten ready-to-use
  templates - Website Redesign, Logo Design, Brand Marketing Campaign,
  Mobile App Development, SEO Audit & Optimization, Social Media
  Management (Monthly), Email Marketing Campaign, E-commerce Store Launch,
  Content Marketing/Blog Strategy, and Video Production - auto-seeded the
  moment the agency is created (both demo agencies and real self-serve
  signups). Every one of them has a real dependency chain built in, not
  just a flat task list with due dates - each task's start offset is
  always calculated to fall on or after everything it depends on is due,
  so instantiating one never accidentally violates the dependency-gate
  rule above. Fully editable/deletable afterwards. Sidebar → Templates to
  see/adjust them, or build entirely new ones with several task rows
  (title, internal/client-visible, priority, start/due day offsets, and
  which earlier rows in the same template it depends on). "New project"
  offers "start from a template" instead of blank, instantiating every
  task pre-scoped exactly as defined, with the real dependency structure
  recreated between the actual tasks it creates.
- **Real timer**: any task → Time logged section → Start timer (live
  elapsed counter) → Stop, which converts the elapsed time into a real
  logged entry. Starting a new timer on a different task automatically
  stops whichever one was already running.
- **Time entry approval**: an agency_admin sees Approve/Reject buttons on
  any pending entry - useful once invoicing sits on top of logged time, so
  you're not billing for hours nobody signed off on.
- **Recurring tasks**: any project → Automations button → set up a
  weekly/monthly recurring task; a background loop (checks every 15
  minutes) creates the real task when it's due and advances to the next
  occurrence.

## Integrations

### Slack — free, ~2 minutes

**This is an agency-wide setting, not a personal one** - one admin connects
it once (same as billing or invites), and from then on it posts activity
from *any* staff member to whoever's watching that Slack channel, not just
the admin who set it up.

1. In Slack: **Settings → Manage apps → (or workspace admin) → search
   "Incoming Webhooks"** → add it to a channel. Slack gives you a URL
   starting with `https://hooks.slack.com/services/...`.
2. In AgencyDesk: sidebar → Integrations → paste that URL → Connect.
3. Click "Send test message" **once**, just to confirm the connection
   itself works and lands in the right channel - this button is a
   diagnostic, not something you need to click again. After that,
   real activity posts automatically with no further action needed.

Wired into a representative subset of events (task created, task status
changed, comment posted, project created) - documented in
`app/notifications.py`, not literally every single event in the system.

### Outgoing webhooks (the Zapier / Make integration point) — free

1. In Zapier: create a Zap with a **"Webhooks by Zapier" → Catch Hook**
   trigger (or in Make: a **Custom webhook** module) - both give you a URL
   to paste, free on their free tiers.
2. In AgencyDesk: Integrations page → paste that URL, check which events
   you want → Add webhook. The signing secret is shown **once** - save it
   if you want to verify payloads are genuinely from AgencyDesk (HMAC-SHA256
   over the raw body, in an `X-AgencyDesk-Signature` header).

### Public API + API keys — free

Integrations page → generate a key (shown once, starts with `ad_live_`) →
use it as a normal `Authorization: Bearer <key>` header against any
endpoint this app itself uses, e.g.:
```bash
curl -H "Authorization: Bearer ad_live_..." http://localhost:8000/projects
```
Revoking a key in the UI takes effect immediately.

### Google Calendar (due-date sync, standups with real Meet links)

**Honest recommendation: this one is worth skipping unless you specifically
want it.** It's the one integration in this project with real friction, and
it's entirely optional - due-date reminders and project standups already
work fully via in-app notifications with zero configuration here.

The friction, if you still want to set it up: Google now requires a
**billing account with a payment method attached** before enabling *any*
API in a Cloud project, even for free-tier-only usage. For an Indian
billing address specifically, Google enforces an identity-verification
process that can involve a card/bank authorization hold - it's described by
Google as a temporary hold rather than a guaranteed charge, but we can't
promise that for your specific bank/card, so proceed with that in mind.

If you decide to go ahead anyway:

1. [console.cloud.google.com](https://console.cloud.google.com) → New
   Project (free to create).
2. **APIs & Services → Library** → search "Google Calendar API" → Enable.
3. **APIs & Services → Google Auth Platform** (this replaced the old
   "OAuth consent screen" menu) → choose **External** user type → fill in
   the basics → on the **Audience** tab, you'll be in **Testing** status
   (free, no verification needed) → **Add users** and add your own Google
   account so you can actually sign in (a testing-mode app is capped at 100
   test users, and sessions can expire after ~7 days, which is fine for
   development).
4. **Data Access** tab → Add scope `.../auth/calendar.events`.
5. **Clients** tab → Create client → Web application → **Authorized
   redirect URIs**, add exactly:
   ```
   http://localhost:8000/integrations/calendar/callback
   ```
6. Copy the Client ID and Client Secret into `backend/.env`:
   ```bash
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   ```
   Restart the backend.
7. Security settings page → Connect Google Calendar → sign in with the
   Google account you added as a test user.

### Project standups (daily/weekly Meet sessions)

Any project → Automations button → set a daily/weekly time and (optionally)
a static meeting link. A background loop (checks every minute) notifies
every assigned member plus the organizer at the scheduled time. If the
organizer has a real Google Calendar connected **and** the server has real
Google credentials configured, it also creates a real Calendar event with a
generated Meet link inviting every member - without that, everyone still
gets notified with the static link, which works fine on its own.

## Team collaboration & agency identity

- **Domain-matched signup**: the founding admin's own email domain
  (`admin@agency.in` → `agency.in`) becomes the agency's staff domain -
  invites to new staff (not clients, who are external by definition) must
  match it. Agencies from before this feature existed are never
  retroactively restricted.
- **Employee records**: when someone accepts a staff invite, they can add
  an employee ID, department, job title, and phone - visible to any admin
  on the Team page, and to the person themselves under Security settings.
- **White-labeling**: Integrations page → Branding - upload a logo and set
  a custom name shown instead of "AgencyDesk" throughout the app and the
  client portal. Deliberately does **not** include actual subdomain/
  custom-domain routing (`clientname.pixelco.agencydesk.com` or a fully
  custom domain) - that's real DNS/reverse-proxy/TLS infrastructure a
  single-process app can't provide; a name and logo give the white-label
  look without pretending to solve hosting infrastructure this project
  was never scoped to touch.
- **Billing receipts**: Billing page now lists every plan-changing event
  (checkout completion or a platform-admin manual override) with a real,
  printable receipt - click "View" then "Print" for a clean, receipt-only
  layout (everything else on the page is hidden via print CSS).
- **1:1 private chat**: sidebar → Private messages - real one-on-one
  threads between staff, optionally scoped to a specific task or project
  (the same two people can have both a general thread and a separate
  task-specific one, and switching between them never bleeds the wrong
  messages in). Supports file/image/video/audio attachments and emoji
  reactions, same as group chat.
- **Richer group chat**: Team chat now supports real file/media/document
  attachments (rendered inline for images/video/audio, a download link
  otherwise), emoji reactions with a quick-pick bar, and polls (create,
  vote, change your vote) with live result bars.

## Notes on a few implementation details

- **File storage**: uploaded files are written to `backend/uploads/`,
  namespaced by `agency_id/task_id/` - this directory is gitignored since
  it's regenerated by `seed.py` and grows with real usage. Downloads go
  through `GET /files/{id}/download`, which applies the exact same
  visibility check as every other task-scoped endpoint.
- **Interactive API docs**: `http://localhost:8000/docs` while the backend
  is running - useful for demonstrating endpoints directly in the Loom.
- **Role/status changes take effect live**: a session token bakes in the
  role at the moment it's issued, so the frontend quietly calls
  `POST /auth/refresh-session` every 6 seconds and swaps in a fresh token
  reflecting the current membership - promoting/demoting someone, or
  putting them on standby/removing them, takes effect within that window
  without requiring a manual logout. If access has actually been revoked,
  that same refresh call returns 401 and the frontend logs the person out
  cleanly instead of leaving them on a dead session.
- **Client conversations are project-scoped and strictly separated**: the
  "Message client"/"Message the agency" panels let either side pick which
  project a conversation is about (or leave it general) - switching between
  them shows only what was said in that exact thread, the same as switching
  contacts in a chat app, with nothing bleeding between General and any
  specific project's conversation.
- **Comment/file author identity is resolved server-side, not just hidden
  in the UI**: a client viewer's API response literally never contains an
  agency staff member's real name (shown as "Agency team" instead) -
  staff viewers always see everyone's real name, including the client's.
- **API keys and webhook/Stripe secrets are hashed or shown exactly once**,
  the same principle as a password - there's no "show it again" recovery
  path if you lose one, only revoke-and-regenerate.

## What's implemented vs. out of scope

Built: project & task boards, client portal with visibility rules, time
tracking, file uploads with client approval, per-project dashboards,
multi-tenancy & the three roles, all five required edge cases, both bonus
features (client intake → project requests, and a full automations/
notifications trigger matrix), and - beyond the original assignment - a
complete path to a sellable SaaS (signup, billing, platform admin, 2FA,
account deletion), a richer core workflow (dependencies, subtasks,
templates, timers, approvals, recurring tasks), and real integrations
(Slack, Zapier/Make webhooks, a public API, Google Calendar/Meet).

**Deliberately not implemented: custom task statuses per agency.** This
would mean converting `Task.status` from a fixed enum to a per-agency
configurable set, touching `tasks.py`, `dashboard.py`, `notifications.py`,
`seed.py`, and multiple existing tests that all reference the enum
directly - the single highest-risk change available in this codebase for
the value it adds, so it was explicitly skipped rather than risk
destabilizing an 82-test suite for a "not everyone wants exactly To
do/In progress/Review/Done" nicety.

The Gantt/timeline view was left as discuss-only per the assignment's scope
— a timeline view would just be a read model over `tasks.due_date`/
`created_at`, no new isolation concerns to design around.

File uploads store real bytes on local disk (see "Notes on a few
implementation details" above) rather than S3/object storage, since the
assignment's focus is data modeling and access control, not infra plumbing.

## Repo layout

```
docker-compose.yml # Postgres only - backend/frontend still run natively
docker/init-db.sql # auto-creates the agencydesk_test database on first boot
backend/
  app/
    models.py             # schema — see composite FK isolation strategy, documented inline
    auth.py                # password hashing, JWT (login/session/platform/mfa_pending token types)
    deps.py                # SessionContext — tenant/role context, plus API-key auth alternate
    access.py              # shared task-visibility gate + ensure_project_assignment
    notifications.py       # the full trigger matrix, one function per event type
    email_service.py       # SMTP with graceful "not configured" fallback
    billing_service.py     # Stripe with graceful "not configured" fallback
    slack_service.py       # Slack Incoming Webhook posting
    webhook_service.py     # signed outgoing webhook delivery (Zapier/Make)
    calendar_service.py    # Google Calendar OAuth scaffold
    routers/                # one file per resource - signup, billing, platform,
                            # project_templates, timer, recurring_tasks, standups,
                            # slack_integration, webhooks, api_keys,
                            # calendar_integration, account, and the original core
  alembic/                 # migrations
  seed.py
  make_superadmin.py        # the only way to grant platform superadmin - no API for it
  tests/
frontend/
  src/
    api.js
    AuthContext.jsx
    pages/                  # Signup, ForgotPassword, ResetPassword, Billing,
                            # PlatformAdmin, SecuritySettings, Templates,
                            # Integrations, Terms, Privacy, plus the original core
    components/             # TaskModal, ProjectAutomationsPanel, ClientLogPanel, etc.
DESIGN.md
```

## Contributing

This started as a solo take-home-turned-portfolio project, so there's no
formal contribution process set up yet. That said:

- Found a real bug? Open an issue with steps to reproduce it.
- Want to suggest a feature or change? Open an issue first to discuss it
  before sending a pull request, so effort isn't spent on something that
  might not fit the project's direction.
- Pull requests should include tests for any behavior they add or change —
  see the `backend/tests/` folder for the existing patterns this project
  follows.

## License

MIT — see [`LICENSE`](./LICENSE) for the full text.