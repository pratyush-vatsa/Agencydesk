# AgencyDesk

A multi-tenant client & project management platform for agency-client work.
One deployment, many agencies; each agency manages its own clients, projects,
and invites clients into a portal scoped to only their own work.

Stack: **FastAPI + SQLAlchemy + Alembic + PostgreSQL** (backend), **React +
Vite** (frontend).

See [`DESIGN.md`](./DESIGN.md) for the write-up on tenant isolation, the
identity model, and the edge cases this was built around.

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

Seed script prints the accounts it creates. Everyone's password is
`password123`. The interesting ones:

| Email | What it is |
|---|---|
| `admin@pixelco.dev` | agency_admin at **Pixel & Co** |
| `dev@pixelco.dev` | agency_member at **Pixel & Co**, assigned to its one project |
| `admin@northwind.dev` | agency_admin at **Northwind Digital** |
| `dev@northwind.dev` | agency_member at **Northwind Digital** |
| `jordan@sharedcontact.dev` | **client contact in both agencies** at once (the "one person, two agencies" case) — logging in shows a context picker |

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

33 tests, organized by the edge cases the assignment calls out:

- `test_tenant_isolation.py` — cross-tenant reads/writes always 404, never leak via list endpoints
- `test_client_visibility.py` — internal content is blocked on every path (list, direct fetch, comments, files, dashboard aggregation), and client-authored comments can't be smuggled in as internal
- `test_identity.py` — one email, two agencies, two different roles, one login
- `test_invites.py` — resending an invite reuses the row instead of duplicating it; accepting the same invite twice is rejected the second time; accepting a second agency's invite reuses an existing identity
- `test_member_removal.py` — unassigning/removing a team member auto-clears their task assignments with an audit trail, a removed member loses access, standby keeps login while clearing assignments, role changes work and can't be used to self-demote, and a role/status change actually takes effect via session refresh (not just baked into a stale token)
- `test_bonus_features.py` — notifications are generated correctly and never leak across agencies even for a person with staff access in two of them; the full send-form → client-submits → admin-reviews → project-created lifecycle, with tenant isolation on the project-request queue and the client activity log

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
   comment on it - only the client-visible one shows up.
4. Check the dashboard stat row on both logins side by side - the client's
   task counts and hours are smaller, because internal tasks/hours are
   excluded from the aggregation too, not just the task list.

## Testing the invite flow

There are two ways to test invites, and you don't need to choose - Option 1
always works with zero setup; Option 2 is worth doing once so you can see a
real email arrive.

### Option 1: Paste the link directly (no setup needed)

1. Sign in as an admin (`admin@pixelco.dev` / `password123`) and go to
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
does send real email.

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
  `POST /auth/refresh-session` every 15 seconds and swaps in a fresh token
  reflecting the current membership - promoting/demoting someone, or
  putting them on standby/removing them, takes effect within that window
  without requiring a manual logout. If access has actually been revoked,
  that same refresh call returns 401 and the frontend logs the person out
  cleanly instead of leaving them on a dead session.
- **Client conversations are project-scoped**: the "Message client"/"Message
  the agency" panels let either side pick which project a conversation is
  about (or leave it general), so discussion about "Website Redesign" and
  "Logo Design" for the same client stay in separate threads instead of one
  blended feed.

## What's implemented vs. out of scope

Built: project & task boards, client portal with visibility rules, time
tracking, file uploads with client approval, per-project dashboards,
multi-tenancy & the three roles, all five required edge cases, and both
bonus features:

- **Client intake -> project requests** - not a public link. The real
  flow: an admin invites a client -> the client accepts and gets portal
  access -> the admin is notified specifically that a client account was
  created -> the admin sends a form to that client from inside the app
  (`/intake-forms`) - either the built-in "New Project Request" template
  (Project Name, Business Name, Requirements, Deadline, Budget, Brand
  Assets) or a fully custom one they build -> the client fills it out
  **inside their authenticated portal** (`GET/POST /my/form-requests`,
  `/form-requests/{id}/submit`) -> submitting the default template
  auto-creates a `ProjectRequest` that **only admins can see and
  accept/reject** (`/project-requests`) -> accepting creates a real
  `Project`. Every step (form sent, submitted, request accepted/rejected)
  plus any freeform messages between staff and the client are recorded on
  one ordered per-client timeline (`ClientLogEntry`, `/clients/{id}/log`) -
  a structured chat/CRM log, not just a comment thread. Covered by
  `tests/test_bonus_features.py`: the full lifecycle end-to-end, a client
  blocked from submitting another client's form, agency_members correctly
  blocked from the project-request review queue, and the client log's
  tenant isolation.
- **Automations & notifications** - a real trigger matrix wired directly
  into the exact code paths that cause each event (see
  `app/notifications.py`): task assigned, task status changed (client
  learns when a client-visible task is marked done), task priority changed
  (client-visible only), new task/project created, a comment landing on a
  task you're connected to (respecting the same client-visibility rule as
  everything else), a file's approval status changing, an invite being
  accepted, a client account being created, a form being sent/submitted, a
  project request being reviewed, and a due-date reminder that runs on an
  hourly background loop (not tied to any request) with a dedup flag so it
  never double-sends. Admins are notified about everything happening in
  their agency via a generic fan-out every trigger calls. Surfaced as an
  in-app notification bell polling every few seconds. Tested for the same
  tenant-isolation guarantee as everything else: the same person being
  staff in two agencies never sees Agency A's notifications while in an
  Agency B session.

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
    models.py       # schema — see composite FK isolation strategy, documented inline
    auth.py         # password hashing, JWT (login token vs scoped session token)
    deps.py         # SessionContext — the one place tenant/role context is derived
    access.py       # shared task-visibility gate reused by comments/files/time
    routers/        # one file per resource
  alembic/           # migrations
  seed.py
  tests/
frontend/
  src/
    api.js
    AuthContext.jsx
    pages/
    components/
DESIGN.md
```
