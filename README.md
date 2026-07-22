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
- Python 3.11+
- Node 18+
- PostgreSQL running locally (or reachable via `DATABASE_URL`)

### 1. Database

```bash
createdb agencydesk
createdb agencydesk_test   # only needed to run the test suite
```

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

20 tests, organized by the edge cases the assignment calls out:

- `test_tenant_isolation.py` — cross-tenant reads/writes always 404, never leak via list endpoints
- `test_client_visibility.py` — internal content is blocked on every path (list, direct fetch, comments, files, dashboard aggregation), and client-authored comments can't be smuggled in as internal
- `test_identity.py` — one email, two agencies, two different roles, one login
- `test_invites.py` — resending an invite reuses the row instead of duplicating it; accepting the same invite twice is rejected the second time; accepting a second agency's invite reuses an existing identity
- `test_member_removal.py` — unassigning/removing a team member auto-clears their task assignments with an audit trail, and a removed member loses access

## What's implemented vs. out of scope

Built: project & task boards, client portal with visibility rules, time
tracking, file uploads with client approval, per-project dashboards,
multi-tenancy & the three roles, and all five edge cases in the brief.

Bonus features (client intake forms, automations/notifications) and the
Gantt/timeline view were left out per the assignment's scope — happy to
discuss how they'd fit into this schema in the interview (short version:
intake forms would be a `FormSubmission` tied to a `Client`+optional
`Project`, gated by the same visibility model; a timeline view is a read
model over `tasks.due_date`/`created_at`, no new isolation concerns).

File "uploads" are stored as a filename + path string (no actual binary
storage/S3 integration) since the assignment's focus is data modeling and
access control, not infra plumbing.

## Repo layout

```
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
