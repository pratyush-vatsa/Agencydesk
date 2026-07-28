# AgencyDesk — Complete Setup & Walkthrough

Every command needed to get the app running, in order, plus a guided tour
of every feature so you know exactly what to click/type to try each one.
This is a companion to `README.md` (which has more explanation of *why*
things work the way they do) - this document is the "just tell me what to
type" version.

---

## Part 1: Prerequisites

Install these three things first:
- **Docker Desktop** — [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/)
- **Python 3.11+**
- **Node 18+**

Open Docker Desktop once and leave it running in the background before continuing.

---

## Part 2: Database

From the root of the project (the folder containing `docker-compose.yml`):

```bash
docker compose up -d
```

That's it — this starts Postgres and automatically creates both the
`agencydesk` and `agencydesk_test` databases the first time it runs.

**Check it worked:**
```bash
docker compose ps
```
You should see the `db` service listed as `healthy`.

---

## Part 3: Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # Windows Git Bash: same command works
                                   # Windows CMD: venv\Scripts\activate.bat
pip install -r requirements.txt
alembic upgrade head
python seed.py
uvicorn app.main:app --reload --port 8000
```

Leave this terminal running. You should see:
```
Login accounts (password: printed above this line, freshly generated each run):
  Pixel & Co     admin  -> admin@pixelco.dev
  Pixel & Co     member -> dev@pixelco.dev
  Northwind      admin  -> admin@northwind.dev
  Northwind      member -> dev@northwind.dev
  Shared contact (client_user in BOTH agencies) -> jordan@sharedcontact.dev
  Platform superadmin (POST /platform/session) -> operator@agencydesk.dev
```

**Confirm the API is alive** (open a new terminal, don't close the one running uvicorn):
```bash
curl http://localhost:8000/health
```
Should return `{"status":"ok"}`.

**No `.env` file is needed for any of this.** Every setting has a working
default baked into the code. You only need one for the optional real
integrations covered in Part 7.

---

## Part 4: Frontend

Open a **new terminal tab** (keep the backend running in the other one):

```bash
cd frontend
npm install
npm run dev
```

It'll print a URL, typically `http://localhost:5173` — open that in your browser.

---

## Part 5: Log in and look around

Use any of these (password is whatever `python seed.py` printed in your terminal - a fresh one is generated every time you run it):

| Email | What you'll see |
|---|---|
| `admin@pixelco.dev` | Full admin view of Pixel & Co — projects, team, billing, everything |
| `dev@pixelco.dev` | A regular team member's view (fewer admin controls) |
| `jordan@sharedcontact.dev` | Client contact in **two different agencies** — you'll see a picker after logging in |
| `operator@agencydesk.dev` | Platform superadmin — drops straight into the operator dashboard, not a normal agency |

---

## Part 6: A guided tour of every feature (in a sensible order to try them)

Do these roughly in order — some build on earlier ones.

### 6.1 — Self-serve signup (try this first, as a NEW agency)
1. Log out, click **"New agency? Create one"** on the login screen
2. Fill in the form — notice it asks for your email, industry, company size, etc.
3. Submit — you're immediately signed in as the founding admin of a brand-new agency, already with 10 ready-made project templates

### 6.2 — Invite a team member (domain-matched)
1. As the admin, go to **Clients & invites**
2. Try inviting `someone@gmail.com` as staff — it'll be **rejected**, because it doesn't match your agency's email domain (derived from the email you signed up with)
3. Invite `anyone@yourowndomain.com` (same domain you signed up with) — this works
4. Copy the invite link shown in the UI, open it in a new tab, fill in a password **and the optional employee fields** (Employee ID, Job title, Department, Phone)
5. Go back to **Team** as the admin — you'll see those employee details listed under the new person's name

### 6.3 — Project templates
1. Sidebar → **Templates** — see all 10 pre-built templates (Website Redesign, Logo Design, etc.), each with a real task dependency chain already mapped out
2. Go to **Projects** → **New project** → pick a template from the dropdown, set a start date → Create
3. Open the new project — every task appears pre-scoped internal/client-visible, with real due dates calculated from your start date

### 6.4 — Task dependencies + the flowchart
1. Open any project, open a task, use the **Dependencies** section to mark it blocked by another task
2. Try changing that task's status to "In progress" *before* its blocker's due date — you'll get a clear error
3. Back on the project board, click **Flowchart** — see the whole dependency graph as a real diagram

### 6.5 — Real timer + time entry approval
1. Open a task → **Time logged** section → **Start timer** → wait a bit → **Stop**
2. As a team member, log time manually, then switch to an admin account and **Approve** or **Reject** it from the same task

### 6.6 — Recurring tasks + standups
1. On a project board, click **Automations**
2. Add a recurring task — the assignee dropdown only shows people already on the project's team (add them via the Team panel first if they're not there yet)
3. Notice a real task is created immediately — go check the project board, it's already sitting there, fully trackable (status, time log, everything) even before the schedule ever fires
4. Add a standup — leave the meeting link blank and see a real, working link get generated automatically (same link every time this project's standup happens - it's persistent, not regenerated)
5. Both notify the relevant people immediately, and both only ever have Add/Delete (no pause)

### 6.7 — Chat: team chat and private messages
1. Open a project → **Team chat** button (only visible if you're on that project's team) → post a message, attach a file/image, add a poll, react with an emoji. Only staff assigned to that specific project can see or join - a different project has a completely separate chat.
2. Sidebar → **Private messages** — start a 1:1 conversation with any colleague; try attaching a file and reacting

### 6.8 — 2FA
1. **Security settings** → **Set up 2FA** → scan the real QR code with Google Authenticator/Authy → enter the code to confirm
2. Log out and back in — you'll be asked for a code
3. **Once enabled, the "Set up 2FA" option correctly disappears** — you'd see "Disable 2FA" instead, since the app now knows your real status

### 6.9 — White-labeling
1. Sidebar → **Integrations** → **Branding** section
2. Upload a logo, change the display name → Save
3. Notice the sidebar's own logo/name updates immediately

### 6.10 — Billing + receipts
1. Sidebar → **Billing** — see the current plan and seat usage
2. If you've set up Stripe test mode (see Part 7), try upgrading — a receipt appears automatically
3. Click **View** on any receipt → **Print** — a clean, receipt-only printout, everything else on the page hidden

### 6.11 — Account data export / deletion
1. **Security settings** → **Export my data** — downloads a real JSON file
2. (Optional, only try this on a throwaway signup account, not a seeded one) **Delete account** — requires re-typing your password and literally typing "DELETE"

### 6.12 — The platform admin view
1. Log in as `operator@agencydesk.dev` — you land straight in the platform dashboard
2. See every agency, suspend/unsuspend one, click into an agency for full detail, try the manual plan override (this also creates a billing receipt)

---

## Part 7: Optional real integrations (all free, none required)

Everything above works with zero setup. These add real external behavior on top:

### Mailtrap (see real invite/reset emails)
1. Sign up free at [mailtrap.io](https://mailtrap.io) → Email Testing → copy the SMTP credentials from your sandbox inbox
2. In `backend/`:
   ```bash
   cp .env.example .env
   ```
3. Edit `backend/.env`, fill in `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `FROM_EMAIL`, `FROM_NAME`
4. Restart the backend (Ctrl+C, then re-run the `uvicorn` command)

### Stripe (real test-mode checkout — no real money involved)
```bash
# Install the Stripe CLI (one-time)
brew install stripe/stripe-cli/stripe        # Mac
# or download from github.com/stripe/stripe-cli/releases

stripe login
stripe listen --forward-to localhost:8000/billing/webhook
```
Leave that `stripe listen` command running in its own terminal tab whenever
testing checkout. Then in `backend/.env`:
```
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_PRO=price_...
STRIPE_PRICE_ENTERPRISE=price_...
```
(Get these from your Stripe Dashboard — see README.md's Billing section for exact click-paths.)
Restart the backend. Test with card `4242 4242 4242 4242`, any future expiry, any CVC.

### Google Calendar (optional — genuinely skippable, real friction involved)
See the README's "Google Calendar" section for the full walkthrough and an
honest note about billing-account friction. Everything else in the app
(due-date reminders, standups) works fully without this.

---

## Part 8: Running the automated tests

First time only:
```bash
docker compose exec db psql -U postgres -c "CREATE DATABASE agencydesk_test;"
```

Every time:
```bash
cd backend
source venv/bin/activate
DATABASE_URL=postgresql://postgres:postgres@localhost/agencydesk_test pytest tests/ -v
```
Expect `151 passed`.

---

## Part 9: Resetting everything from scratch

```bash
docker compose down -v      # wipes all data
docker compose up -d        # recreates fresh, empty databases
cd backend
alembic upgrade head
python seed.py
```

---

## Everyday quick-start (after you've done Parts 1-4 once)

```bash
# Terminal 1
docker compose up -d

# Terminal 2
cd backend && source venv/bin/activate && uvicorn app.main:app --reload --port 8000

# Terminal 3
cd frontend && npm run dev
```
