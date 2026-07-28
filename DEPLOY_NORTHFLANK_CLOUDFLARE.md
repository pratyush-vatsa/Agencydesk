# Deploying AgencyDesk — Northflank (backend + database) + Cloudflare Pages (frontend)

## Why this combination
- Oracle signup is blocked for you right now.
- You already have a GCP free-tier VM running something else and don't want to touch it.
- Render's free tier sleeps when idle.
- Fly.io removed its free tier back in 2024 - it's genuinely pay-as-you-go now, not what you're looking for.

**Cloudflare Pages** hosts the frontend as static files - no server exists to sleep, at any traffic level, free forever.

**Northflank**'s free "Developer Sandbox" tier includes always-on compute with no forced sleep, 2 free services, and 1 free database - confirmed as current, genuinely free tier behavior, not a time-limited trial.

**One honest caveat, same as always**: free-tier terms shift across providers over time - worth a quick check of Northflank's current pricing page before you rely on this long-term, same as I'd say about any provider.

---

## Part 1 — Create your Northflank account and project

1. Go to **northflank.com** → sign up (free) - connect your GitHub account when prompted, since both your services will build directly from your repo
2. **Create a project** → name it `agencydesk` → pick a region close to you or your expected users
3. A project is just a container for everything below - your database, your backend service, and their shared secrets all live inside this one project

## Part 2 — Deploy the database

1. Inside your project → **Addons** → **Create new addon**
2. Choose **PostgreSQL** → pick the smallest/free-eligible size offered
3. Give it a name, e.g. `agencydesk-db`
4. Create it, and wait for it to become healthy
5. Once running, open it and find its **connection details** (host, port, user, password, database name) - Northflank also lets you create a **secret group** that automatically injects these into any service you attach it to, which is the recommended approach (see Part 4)

## Part 3 — Create the backend service

1. Inside your project → **Services** → **Create new service**
2. **Repository**: select your `agencydesk` GitHub repo, and the branch to build from (`main`)
3. **Build options**: choose **Dockerfile** → set the Dockerfile path to `backend/Dockerfile` and the build context to `backend`
   (Your repo has both `backend/` and `frontend/` folders, so this tells Northflank exactly which one to build - without this, it would try to build from the repo root and fail to find your Python dependencies.)
4. **Networking**: Northflank auto-detects the exposed port from your Dockerfile (`EXPOSE 8000`, already correctly set) - confirm the port shows as `8000` and is marked **publicly accessible**, protocol **HTTP**
5. Don't click Create yet - continue to Part 4 for environment variables first

## Part 4 — Set environment variables and attach the database

1. On the same service-creation screen (or **Environment** tab if editing after creation) → **Runtime variables**
2. Attach the Postgres addon's secret group here (Northflank auto-appends variables like `DB_URL`/`DB_PASSWORD` - alias these to build the connection string, or simply add `DATABASE_URL` manually using the connection details from Part 2:
   ```
   DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/<database>
   ```
3. Add every other variable your backend needs:
   ```
   JWT_SECRET=<generate with: openssl rand -hex 32>
   APP_BASE_URL=https://theagencydesk.com
   API_BASE_URL=https://api.theagencydesk.com
   CORS_ALLOWED_ORIGINS=https://theagencydesk.com
   SMTP_HOST=smtp.resend.com
   SMTP_PORT=587
   SMTP_USER=resend
   SMTP_PASSWORD=<your Resend API key>
   FROM_EMAIL=invites@theagencydesk.com
   FROM_EMAIL_INVITES=invites@theagencydesk.com
   FROM_EMAIL_SUPPORT=support@theagencydesk.com
   FROM_EMAIL_NOREPLY=noreply@theagencydesk.com
   FROM_NAME=AgencyDesk
   GOOGLE_CLIENT_ID=<your client id>
   GOOGLE_CLIENT_SECRET=<your client secret>
   STRIPE_SECRET_KEY=<your Stripe test key>
   ```
4. Click **Create service** - Northflank builds your Docker image and deploys it

## Part 5 — Verify it's actually running

Northflank gives your service a default URL (something like `https://p01--agencydesk-api--xxxxx.code.run`). Visit `<that-url>/health` in your browser or:
```bash
curl https://your-service-url/health
```
Expect: `{"status":"ok"}`

If it fails, check the **Logs** tab on the service in the Northflank dashboard.

## Part 6 — Connect api.theagencydesk.com

1. Service → **Networking** → **Domains** → **Add domain**
2. Enter `api.theagencydesk.com`
3. Northflank shows you the exact DNS record to add (typically a CNAME) - add it in **Cloudflare → theagencydesk.com → DNS**
4. Wait a few minutes, then confirm:
   ```bash
   curl https://api.theagencydesk.com/health
   ```

## Part 7 — Deploy the frontend to Cloudflare Pages

1. **dash.cloudflare.com** → **Workers & Pages** → **Create** → **Pages** → **Connect to Git** → pick your repo
2. Build settings:
   - Framework preset: **Vite**
   - Build command: `npm run build`
   - Build output directory: `dist`
   - Root directory: `frontend`
3. **Environment variables** → `VITE_API_URL` = `https://api.theagencydesk.com`
4. **Save and Deploy** → confirm the `*.pages.dev` URL loads correctly first
5. **Custom domains** → add `theagencydesk.com` (and `www.theagencydesk.com` if wanted)

## Part 8 — Run the migration and seed data

Northflank services have a **shell/console** you can open per-deployment (Service → **Shell** tab, or via their CLI `northflank exec`):
```bash
alembic upgrade head
```
This normally runs automatically as part of your Dockerfile's `CMD`, but confirm it completed successfully by checking the deploy logs.

**Do not run `python seed.py` against this production database** - as covered earlier, you're building real demo agencies (Avionic Studio, Synaptrix) through genuine signup instead, which is both safer and a better demo.

## Part 9 — Go live and test

1. Visit `https://theagencydesk.com`
2. Sign up as **Avionic Studio** using `admin@avionicstudio.com` → check your real inbox (Cloudflare catch-all) for the verification email → click it
3. Invite `member1@avionicstudio.com` / `member2@avionicstudio.com` → accept from your inbox
4. Add a client using `pratyushvatsa11@gmail.com` → check that inbox
5. Connect Google Calendar as `admin@avionicstudio.com` → succeeds (test-user allowlisted)
6. Repeat entirely separately for **Synaptrix**, proving genuine tenant isolation

## Everyday updates from here on
```bash
git push
```
Cloudflare Pages redeploys the frontend automatically. For the backend, Northflank can be configured to auto-redeploy on every push to `main` (toggle this in the service's build settings), or you can trigger a manual rebuild from the dashboard's **Builds** tab.
