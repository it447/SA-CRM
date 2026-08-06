# Scale Army CRM — Setup Guide

A private CRM for your team: contacts, companies, and deals, with real logins for
everyone (not one shared password like the other two tools).

Total setup time: ~30 minutes.

---

## WHAT YOUR TEAM GETS

- Login page - everyone gets their own email + password
- Dashboard with contact/company/deal counts and pipeline value
- Contacts and companies with a searchable, sortable list and a detail page
  (notes, tasks, "log a call") for each one
- Deals as a drag-and-drop board (kanban), grouped by stage
- Custom fields you can add yourself, no code - e.g. add a "Tier" dropdown to
  contacts from the app
- An admin page to invite teammates, deactivate people who leave, and control who's
  an admin vs. a regular user

---

## STEP 1 — Create a database (Neon, free)

This is the one real difference from the other two tools: this app needs a proper
database, not just Redis.

1. Go to [neon.tech](https://neon.tech) → sign up → Create a project.
2. Once it's created, find the **connection string** on the project dashboard. Use
   the one that says **"Pooled connection"** (it has `-pooler` in the middle) - copy
   it, you'll need it in Step 5.
3. Still on Neon, open the **SQL Editor** (left sidebar).
4. Open `migrations/001_init.sql` from this repo, copy its entire contents, paste
   into the SQL Editor, and click Run.
5. Do the same with `migrations/002_seed.sql` (open it, copy, paste, Run). This just
   creates a starting sales pipeline with some default stages (New, Qualified,
   Proposal, Negotiation, Won, Lost) so deals have somewhere to go.

That's it for the database - the tables are all set up.

---

## STEP 2 — Set up Upstash (same as the other two tools)

If you already have an Upstash database from Automation Hub or the Cold Email
Sequencer, you can reuse it (this app only stores login sessions there, it won't
collide with anything). Otherwise:

1. Go to [upstash.com](https://upstash.com) → sign up → Create Database.
2. Scroll to the REST API section → copy:
   - `UPSTASH_REDIS_REST_URL`
   - `UPSTASH_REDIS_REST_TOKEN`

---

## STEP 3 — Set up Resend (for invite emails)

When you invite a teammate from the Users page, the app emails them a link to set
their password. That email is sent through Resend.

1. Go to [resend.com](https://resend.com) → sign up (free tier covers this easily).
2. Add and verify a sending domain (Resend walks you through the DNS records - same
   idea as verifying a domain anywhere else, just a couple of DNS entries).
3. Create an API key → copy it.

**You can skip this step for now if you want** - invites will still work, the app
will just show you the invite link directly instead of emailing it, and you can
paste it into a Slack DM yourself.

---

## STEP 4 — Upload to GitHub

1. github.com → + → New repository.
2. Name it, e.g. `sa-crm` → Private → Create.
3. Upload all the files from this project, keeping the folder structure (`api/`,
   `public/`, `migrations/` all need to stay intact).
4. Commit.

---

## STEP 5 — Deploy on Vercel

1. vercel.com → sign in with GitHub → New Project → select your repo → Import.
2. Default settings → Deploy → wait ~1 minute.
3. Go to Settings → Environment Variables and add:

| Name | Value |
|---|---|
| `DATABASE_URL` | the pooled connection string from Neon (Step 1) |
| `UPSTASH_REDIS_REST_URL` | from Upstash (Step 2) |
| `UPSTASH_REDIS_REST_TOKEN` | from Upstash (Step 2) |
| `APP_BASE_URL` | your Vercel URL, e.g. `https://sa-crm.vercel.app` |
| `SESSION_TTL_SECONDS` | `43200` (12 hours - how long you stay logged in while active) |
| `BOOTSTRAP_ADMIN_EMAIL` | your own email - used once to create the first admin login |
| `BOOTSTRAP_ADMIN_PASSWORD` | a password you'll type in on your first login |
| `RESEND_API_KEY` | from Resend (Step 3) - leave blank to skip invite emails for now |
| `RESEND_FROM_EMAIL` | e.g. `Scale Army CRM <crm@yourdomain.com>` |

4. Redeploy after adding the environment variables (Vercel usually prompts you to).

---

## STEP 6 — Log in and invite your team

1. Go to `https://your-deployment.vercel.app/login.html`.
2. Log in with the `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` you set in
   Step 5. This creates your admin account automatically - it only works this one
   time, so don't lose those values before your first login.
3. Go to the **Users** page (left sidebar) → **Invite user** → enter their name,
   email, and whether they should be an Admin or a regular Member.
4. If Resend is set up, they'll get an email with a link to set their password. If
   not, you'll see the invite link on screen - copy it and send it to them yourself
   (Slack, text, whatever's easiest).

From here, everyone logs in with their own email and password. Admins can see the
Users page and manage the team; regular Members can't.

---

## Adding custom fields

You don't need a developer for this part. From the Contacts or Companies page, when
you add or edit a record, any custom fields already defined will show up in the
form automatically. To add a new one for the first time, ask whoever manages the
deployment to add it via the `/api/properties/create` endpoint (a one-time step per
field) - a simple form for this directly in the app is planned but not built yet in
Phase 1.

---

## Troubleshooting

- **"Incorrect email or password" on your very first login** - double check
  `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set in Vercel exactly as
  you're typing them, and that you redeployed after adding them.
- **Invite says "couldn't be sent"** - `RESEND_API_KEY` isn't set or the sending
  domain isn't verified yet. The invite still works - use the link shown on screen.
- **Deals page says "No pipeline configured"** - `migrations/002_seed.sql` wasn't run
  against your database yet. Go back to Step 1.4.
