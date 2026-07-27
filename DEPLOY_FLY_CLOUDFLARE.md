# Deploying AgencyDesk — Fly.io (backend + database) + Cloudflare Pages (frontend)

## Why this combination, given your constraints
- Oracle signup is blocked for you right now.
- You already have a GCP free-tier VM running something else and don't want to add load to it or risk exceeding the free tier.
- Render's free tier sleeps when idle — not acceptable.

**Cloudflare Pages** hosts the frontend as static files on their CDN — there's no server to sleep, at any traffic level, ever, and it's free with no time limit.

**Fly.io** runs the backend + database as a real always-on machine (not scale-to-zero like Cloud Run, not sleep-on-idle like Render's free tier) — the closest realistic equivalent to what Oracle would have given you.

**One honest caveat**: free-tier terms across every provider change fairly often. Fly.io currently requires a card on file even for its free monthly usage allowance (it won't charge you if you stay within it, but it's not literally card-free like Oracle's compute tier). Double-check Fly.io's current pricing page before committing, in case anything's changed since this guide was written.

---

## Part 1 — Push your code to GitHub (if you haven't already)
Both Fly.io and Cloudflare Pages deploy from a git repository.
```bash
cd agencydesk
git remote add origin <your-github-repo-url>
git push -u origin main
```

## Part 2 — Install the Fly CLI and sign up
```bash
curl -L https://fly.io/install.sh | sh
```
(Windows: `pwsh -Command "iwr https://fly.io/install.ps1 -useb | iex"`)

```bash
fly auth signup
```
This is where you'll add a payment method — again, you won't be charged if you stay within the free monthly allowance, but the card is required upfront.

## Part 3 — Create the Postgres database on Fly
```bash
fly postgres create --name agencydesk-db --region iad --vm-size shared-cpu-1x --volume-size 1
```
Pick the smallest size options offered — plenty for a portfolio project. Note the connection details it prints at the end (you won't need to copy them manually — Part 5 attaches this automatically).

## Part 4 — Deploy the backend
```bash
cd backend
fly launch --no-deploy --copy-config --name agencydesk-api
```
When it asks "Would you like to set up a Postgresql database?" — say **no** (you already made one in Part 3). When it asks about a Redis database, say no too.

Attach the database you already created:
```bash
fly postgres attach agencydesk-db --app agencydesk-api
```
This automatically sets a `DATABASE_URL` secret on the backend app pointing at the right database — you don't need to construct that string by hand.

Set the rest of the secrets:
```bash
fly secrets set JWT_SECRET=$(openssl rand -hex 32) --app agencydesk-api
fly secrets set APP_BASE_URL=https://theagencydesk.com --app agencydesk-api
fly secrets set API_BASE_URL=https://api.theagencydesk.com --app agencydesk-api
fly secrets set CORS_ALLOWED_ORIGINS=https://theagencydesk.com --app agencydesk-api
```
(Add `SMTP_*`, `STRIPE_*`, `GOOGLE_*` the same way if/when you connect those — all optional, see `.env.production.example` for the full list of names.)

Now deploy:
```bash
fly deploy
```

Confirm it's actually up:
```bash
curl https://agencydesk-api.fly.dev/health
```
Should return `{"status":"ok"}`.

Seed real demo data:
```bash
fly ssh console --app agencydesk-api -C "python seed.py"
```

## Part 5 — Connect api.theagencydesk.com to the backend
```bash
fly certs add api.theagencydesk.com --app agencydesk-api
fly certs show api.theagencydesk.com --app agencydesk-api
```
The second command prints the exact DNS records to create. Add them at your domain registrar (or in Cloudflare's DNS tab if your domain's nameservers point there — see Part 7):
```
api.theagencydesk.com   CNAME   agencydesk-api.fly.dev
```
Wait a few minutes, then confirm:
```bash
curl https://api.theagencydesk.com/health
```

## Part 6 — Deploy the frontend to Cloudflare Pages
1. **dash.cloudflare.com** → sign up (free, no card needed for Pages) → **Workers & Pages → Create → Pages → Connect to Git**
2. Pick your GitHub repo
3. Build settings:
   - **Framework preset**: Vite
   - **Build command**: `npm run build`
   - **Build output directory**: `dist`
   - **Root directory**: `frontend`
4. **Environment variables** (before the first deploy, or redeploy after adding): `VITE_API_URL` = `https://api.theagencydesk.com`
5. Click **Save and Deploy**

Cloudflare builds and gives you a `*.pages.dev` URL immediately — confirm the app loads there first, before moving to the custom domain.

## Part 7 — Point theagencydesk.com at Cloudflare Pages
1. In the same Cloudflare dashboard: **Add a site** → enter `theagencydesk.com` → follow the prompts to change your domain's nameservers at your registrar to Cloudflare's (this is how Cloudflare Pages custom domains work — your whole domain's DNS moves to Cloudflare, which is free and also gives you free DNS-only hosting for the `api.` subdomain from Part 5)
2. Once nameservers have propagated (can take a few hours): open your Pages project → **Custom domains** → **Set up a custom domain** → enter `theagencydesk.com` → Cloudflare handles the DNS record and HTTPS certificate automatically
3. Repeat for `www.theagencydesk.com` if you want that to work too

## Part 8 — Go live
Visit `https://theagencydesk.com` — you're live, on your own domain, on infrastructure that won't sleep and won't touch your existing GCP instance.

## Everyday updates from here on
```bash
git push                                    # Cloudflare Pages redeploys the frontend automatically
cd backend && fly deploy                    # redeploy the backend after a change
```

## Checking on things
```bash
fly status --app agencydesk-api             # is the backend machine actually running?
fly logs --app agencydesk-api               # tail the backend's logs
fly postgres list                           # confirm the database is healthy
```
