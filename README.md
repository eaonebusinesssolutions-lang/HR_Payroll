# HR & Payroll System

A single-organization HR and payroll web app: employees, departments, attendance,
leave requests, salary structures, monthly payroll runs, and downloadable PDF
payslips. Built with Flask + SQLAlchemy, backed by a real database (SQLite by
default, PostgreSQL in production).

## What it does

- **Employees** — add/edit employee records (ID, designation, department, bank
  details, PAN/UAN, join/leave dates).
- **Departments** — simple department list, employees can be assigned to one.
- **Salary structures** — per-employee Basic/HRA/Conveyance/Medical/Special
  Allowance plus PF %, professional tax, and TDS. Updating salary creates a new
  version; past payslips keep using what was in effect at the time.
- **Attendance** — mark daily status (Present/Absent/Leave/Half Day/Holiday) per
  employee. Unmarked days are assumed Present.
- **Leave requests** — submit, approve, or reject; approved leave is mirrored
  into attendance automatically so it feeds payroll proration.
- **Payroll runs** — one click generates a payslip for every active employee
  with a salary structure for a given month/year, prorated by attendance. Each
  month/year can only be run once (delete isn't exposed in the UI on purpose —
  payroll history should be immutable).
- **Payslip PDFs** — every payslip can be downloaded as a PDF. The PDF is built
  with reportlab's auto-wrapping table/paragraph layer, so long names,
  addresses, or values wrap instead of overlapping (this replaces the earlier
  single-file HTML/jsPDF version, where the fixed-width, coordinate-based
  layout was the direct cause of overlapping text).

## Login

On first startup the app creates one admin user automatically:

- Username: `admin`
- Password: `admin123`

**Change this password immediately** from the Settings page after your first
login. In production, also set `DEFAULT_ADMIN_USER` / `DEFAULT_ADMIN_PASSWORD`
env vars before the first run so a weak default password is never live, even
briefly.

## Run it locally

Requires Python 3.10+.

```bash
cd hr_payroll_system
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000 and log in with the admin credentials above. Data is
stored in `instance/hr_payroll.db` (SQLite) — back this file up as needed.

## Deploy for free

Checked in July 2026, no credit card required for either option:

### Option A: PythonAnywhere (recommended — genuinely free and persistent)

Render's free web services have **no persistent disk** (any SQLite file gets
wiped on every restart/redeploy) and Render's free Postgres **expires 30 days
after creation** — neither is a real fit for an app meant to keep HR data
around. PythonAnywhere's free tier gives you one always-reachable web app
*with* a persistent filesystem, which is exactly what this app needs, and it
never asks for a card.

1. Sign up free at [pythonanywhere.com](https://www.pythonanywhere.com) (no
   card needed).
2. Open a **Bash console** (Consoles tab → Bash) and get the code onto your
   account, either:
   - `git clone https://github.com/<you>/<your-repo>.git hr_payroll_system`
     (github.com is on PythonAnywhere's free-tier allowlist, so this works), or
   - zip this folder locally, upload it via the **Files** tab, then
     `unzip hr_payroll_system.zip` in the Bash console.
3. Still in the Bash console, create a virtualenv and install dependencies
   (skip gunicorn/psycopg2 — PythonAnywhere uses its own WSGI server and
   SQLite, not Postgres):
   ```bash
   mkvirtualenv --python=/usr/bin/python3.10 hrenv
   cd hr_payroll_system
   pip install Flask Flask-SQLAlchemy SQLAlchemy Werkzeug reportlab
   ```
4. Go to the **Web** tab → **Add a new web app** → **Manual configuration** →
   pick the matching Python version → set the virtualenv path to
   `/home/yourusername/.virtualenvs/hrenv`.
5. Click the WSGI configuration file link on the Web tab and replace its
   contents using `wsgi_pythonanywhere_example.py` in this folder as a
   template — set your real project path, `SECRET_KEY`, and
   `DEFAULT_ADMIN_PASSWORD` there.
6. Hit the green **Reload** button on the Web tab, then open
   `https://yourusername.pythonanywhere.com` and log in.
7. PythonAnywhere free sites stay up indefinitely as long as you log in at
   least once every 3 months (there's an "extend" button if you get a
   reminder) — no other maintenance needed.

### Option B: Render (fine if you pair it with a separate free database)

The `render.yaml` and `Procfile` in this folder still work if you'd rather use
Render's git-push auto-deploy. Push the folder to GitHub, then in Render click
**New > Blueprint** and point it at the repo — it provisions the web service
and a Postgres database from `render.yaml` automatically, and `DATABASE_URL`
is wired up for you. The catch: Render's free Postgres **expires after 30
days**, so for anything beyond a demo, swap it for a free-forever Postgres
from [Neon](https://neon.tech) or [Supabase](https://supabase.com) (both have
no-card free tiers) and paste that connection string into Render's
`DATABASE_URL` env var instead. Either way, the free *web service* itself
spins down after 15 minutes idle and takes ~30–60s to wake back up on the next
request — acceptable for an internal admin tool, just not instant.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Flask session signing key | `dev-secret-change-me` (change in production) |
| `DATABASE_URL` | SQLAlchemy database URL | SQLite file under `instance/` |
| `DEFAULT_ADMIN_USER` | Username created on first run | `admin` |
| `DEFAULT_ADMIN_PASSWORD` | Password created on first run | `admin123` |
| `PORT` | Port for local `python app.py` runs | `5000` |

## Notes and known simplifications

- **Single organization, single login role.** Everyone who logs in has full
  admin access — there's no employee self-service portal or manager/HR role
  split. Say the word if you need either and it can be added.
- **Payroll math is simplified.** PF is a flat % of Basic, professional tax and
  TDS are fixed amounts you set per employee rather than computed from tax
  slabs. This is meant as a solid starting point, not a substitute for a
  statutory payroll/tax engine — verify figures against local regulations
  before relying on it for compliance.
- **Attendance-based proration** assumes any day with no attendance record is
  a paid present day. Mark absences/leave explicitly for accurate proration.
