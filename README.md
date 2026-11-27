# Online Feedback Collector with Admin Dashboard

A full-stack web app that collects feedback (name, email, 1-5 rating, comments), stores it in SQLite
and shows an admin dashboard with totals, average rating, charts, search, CSV export and a JSON API.

**Stack:** HTML, CSS, JavaScript (AJAX `fetch`), Bootstrap 5 · Python Flask · SQLite · Jinja2 · Chart.js

## Features

| Required (from the brief) | Extra |
|---|---|
| Home page + feedback form (name, email, rating, comments) | Rating picker with keyboard support and a live character counter |
| JavaScript submit with AJAX (falls back to normal form post) | Client-side **and** server-side validation |
| `POST /submit-feedback` stores data in SQLite | Honeypot field and per-IP rate limit against spam |
| `/admin-dashboard` lists all feedback | Search, rating filter and pagination |
| Total count and average rating | % satisfied (rated 4-5) |
| Bar and pie charts | Bar, doughnut (sentiment) and 14-day trend charts |
| CSV export | Export respects active filters; protects against CSV formula injection |
| **Bonus:** admin login | Hashed password, CSRF protection, safe redirects |
| **Bonus:** `/api/feedback` JSON | Works with admin session or an `X-API-Key` header |
| **Bonus:** Bootstrap | Responsive, accessible (focus states, skip link, reduced motion) |
| **Bonus:** deployment | `Procfile`, `render.yaml`, `runtime.txt`, env-based config |
| | Delete entries, demo-data seeder, automated tests (pytest) |

## Project structure

```
OnlineFeedbackCollector/
├── app.py              Flask backend (routes, DB, validation, auth)
├── requirements.txt    Python packages
├── database.db         SQLite database (empty, schema created automatically)
├── seed_data.py        Optional demo data
├── static/css/style.css
├── static/js/script.js Form validation + AJAX submit
├── templates/          layout.html, index.html, admin.html, login.html, error.html
├── tests/test_app.py   Automated tests
├── Procfile, render.yaml, runtime.txt, .env.example
└── README.md
```

## Run locally

```bash
python -m venv venv
venv\Scripts\activate          # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 for the form and http://127.0.0.1:5000/admin-login for the dashboard.

Default admin login for local use: **admin / admin123**. Change it before deploying (see below).

Optional demo data: `python seed_data.py` (adds 40 sample responses).
Run the tests: `python -m pytest`

## Routes

| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Home page with feedback form |
| `/submit-feedback` | POST | Validate and store feedback (form or JSON) |
| `/admin-login`, `/admin-logout` | GET/POST, POST | Admin session |
| `/admin-dashboard` | GET | Summary, charts, searchable table (`?q=&rating=&page=`) |
| `/export-csv` | GET | Download feedback as CSV (same filters) |
| `/api/feedback` | GET | All feedback + summary as JSON |
| `/admin/delete/<id>` | POST | Delete one entry |

## Database

```sql
Feedback(id INTEGER PK AUTOINCREMENT, name TEXT, email TEXT,
         rating INTEGER CHECK(1..5), comments TEXT, date_submitted TEXT)
```

## Configuration (environment variables)

| Variable | Meaning | Default |
|---|---|---|
| `SECRET_KEY` | Signs login sessions | dev value (change it!) |
| `ADMIN_USERNAME` | Admin username | `admin` |
| `ADMIN_PASSWORD` | Admin password | `admin123` |
| `API_KEY` | Optional key for `/api/feedback` | empty (disabled) |
| `DATABASE_PATH` | SQLite file location | `./database.db` |

## Deploy on Render (free)

1. Push this folder to a GitHub repository.
2. On https://render.com choose **New > Blueprint** (uses `render.yaml`) or **New > Web Service**
   with build command `pip install -r requirements.txt` and start command `gunicorn app:app`.
3. In Environment, set `ADMIN_PASSWORD` and `SECRET_KEY`.
4. Free instances have a temporary disk, so data resets on redeploy. Attach a Render Disk and set
   `DATABASE_PATH` to a path on it if you need the data to persist.

PythonAnywhere also works: upload the folder, create a virtualenv, and point the WSGI file at `app`.

## Push to GitHub

```bash
git init
git add .
git commit -m "Online Feedback Collector with Admin Dashboard"
git branch -M main
git remote add origin https://github.com/<your-username>/OnlineFeedbackCollector.git
git push -u origin main
```
