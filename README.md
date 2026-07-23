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

27 tests, organized by the edge cases the assignment calls out:

- `test_tenant_isolation.py` — cross-tenant reads/writes always 404, never leak via list endpoints
- `test_client_visibility.py` — internal content is blocked on every path (list, direct fetch, comments, files, dashboard aggregation), and client-authored comments can't be smuggled in as internal
- `test_identity.py` — one email, two agencies, two different roles, one login
- `test_invites.py` — resending an invite reuses the row instead of duplicating it; accepting the same invite twice is rejected the second time; accepting a second agency's invite reuses an existing identity
- `test_member_removal.py` — unassigning/removing a team member auto-clears their task assignments with an audit trail, and a removed member loses access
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

## Notes on a few implementation details

- **File storage**: uploaded files are written to `backend/uploads/`,
  namespaced by `agency_id/task_id/` - this directory is gitignored since
  it's regenerated by `seed.py` and grows with real usage. Downloads go
  through `GET /files/{id}/download`, which applies the exact same
  visibility check as every other task-scoped endpoint.
- **Real invite emails**: copy `backend/.env.example` to `backend/.env` and
  fill in SMTP credentials (Mailtrap's free sandbox inbox is the easiest way
  to test this without touching a real inbox; Gmail with an App Password
  sends real emails) and invites are emailed automatically when created or
  resent. Without SMTP configured, invites still work exactly the same -
  the link just isn't emailed, and shows up in the "Pending invites" list
  in the UI for you to copy manually instead.
- **Interactive API docs**: `http://localhost:8000/docs` while the backend
  is running - useful for demonstrating endpoints directly in the Loom.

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
