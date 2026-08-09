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

That's it - you do **not** need to open Neon's SQL Editor or paste any SQL by hand.
The app creates its own tables automatically the very first time anyone logs in (see
Step 6), and from then on, any new migration that gets added to the repo can be
applied with one click from **Settings → Admin** - no more manual copy-pasting into
a database console, even as this app keeps growing.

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
   Step 5. This one login sets up all the database tables and creates your admin
   account in a single step - it only works this once, so don't lose those values
   before your first login.
3. Go to **Settings** (left sidebar) → **Users** tab → **Invite user** → enter their
   name, email, and whether they should be an Admin or a regular Member.
4. If Resend is set up, they'll get an email with a link to set their password. If
   not, you'll see the invite link on screen - copy it and send it to them yourself
   (Slack, text, whatever's easiest).

From here, everyone logs in with their own email and password. Only admins see the
Users tab in Settings and can manage the team; regular Members can't.

---

## Adding custom fields

You don't need a developer for this part. Go to **Settings → Properties → Add
property**, pick which kind of record it's for (Contact/Company/Deal), give it a
label and a type, and it shows up automatically the next time anyone adds or edits
that kind of record - no code, and any team member can add one, not just admins.

## Adding pipelines or changing stages

Also in **Settings → Pipelines** (or the "Manage pipelines" link on the Deals page):
**Add pipeline** creates a new one seeded with the same default stages, which you can
then rename, mark as Won/Lost, or archive. A stage that still has deals in it can't be
archived until those deals are moved or archived first, so nothing silently disappears
from the board.

## Importing contacts from a CSV

On the **Contacts** page, click **Import CSV**. Expected columns: `email` (required),
`firstname`, `lastname`, `phone`, `company_domain`, `source` - plus any column whose
name matches a custom property you've already added. If a row's email matches an
existing contact, that contact is updated instead of a duplicate being created, so
it's safe to re-import the same export more than once.

## Lists and Reports

**Lists** (left sidebar) let you segment contacts or companies two ways: a **static**
list you build by hand (search, check the ones you want, add them), or a **dynamic**
list that's really a saved filter - e.g. "source is website" - and always shows
whoever currently matches, with nothing to re-run or refresh.

**Reports** (left sidebar) shows pipeline value by stage, deals won vs. lost over
time, and new contacts over time by source, with a date range and pipeline filter at
the top. Click "View as table" under any chart for the raw numbers.

## Applying new database updates

Every so often a change needs a database update (a new field, a new table). You'll
never need to touch Neon's SQL Editor for this. Go to **Settings → Admin** (admin
only) and click **Run pending migrations** - it shows which updates are already
applied and which are pending, and applies whatever's new. Safe to click any time,
even if there's nothing to do.

---

## Troubleshooting

- **"Incorrect email or password" on your very first login** - double check
  `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set in Vercel exactly as
  you're typing them, and that you redeployed after adding them.
- **Invite says "couldn't be sent"** - `RESEND_API_KEY` isn't set or the sending
  domain isn't verified yet. The invite still works - use the link shown on screen.
- **Deals page says "No pipeline configured"** or any page shows a red "Something
  went wrong loading this page" banner - go to **Settings → Admin** and click **Run
  pending migrations**.
