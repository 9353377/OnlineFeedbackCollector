import csv
import io
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
# Render (and most hosts) sit behind a proxy: read the real visitor IP from X-Forwarded-For.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
    DATABASE=os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "database.db")),
    ADMIN_USERNAME=os.environ.get("ADMIN_USERNAME", "admin"),
    # Set ADMIN_PASSWORD_HASH (or ADMIN_PASSWORD) in the environment for real deployments.
    ADMIN_PASSWORD_HASH=os.environ.get("ADMIN_PASSWORD_HASH")
    or generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin123")),
    API_KEY=os.environ.get("API_KEY", ""),
    PER_PAGE=10,
    RATE_LIMIT_ENABLED=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

RATING_LABELS = {1: "Poor", 2: "Fair", 3: "Good", 4: "Very good", 5: "Excellent"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS Feedback (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL,
    email          TEXT    NOT NULL,
    rating         INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comments       TEXT    NOT NULL,
    date_submitted TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


# --------------------------------------------------------------------------
# Database helpers
# --------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(app.config["DATABASE"])
    db.executescript(SCHEMA)
    db.commit()
    db.close()


# --------------------------------------------------------------------------
# Security helpers: login, CSRF, rate limiting
# --------------------------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    sent = request.form.get("_csrf", "")
    if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
        abort(400, "Invalid or missing security token. Reload the page and try again.")


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.globals["RATING_LABELS"] = RATING_LABELS

_hits = defaultdict(list)


def rate_limited(ip, limit=5, window=600):
    """Allow `limit` submissions per `window` seconds per IP (in memory)."""
    if not app.config["RATE_LIMIT_ENABLED"]:
        return False
    now = time.time()
    _hits[ip] = [t for t in _hits[ip] if now - t < window]
    if len(_hits[ip]) >= limit:
        return True
    _hits[ip].append(now)
    return False


def safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def validate_feedback(data):
    errors = {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    comments = (data.get("comments") or "").strip()
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = None

    if not 2 <= len(name) <= 100:
        errors["name"] = "Enter your name (2 to 100 characters)."
    if not EMAIL_RE.match(email) or len(email) > 150:
        errors["email"] = "Enter a valid email address."
    if rating not in RATING_LABELS:
        errors["rating"] = "Choose a rating from 1 to 5."
    if not 5 <= len(comments) <= 1000:
        errors["comments"] = "Comments must be 5 to 1000 characters."
    return {"name": name, "email": email, "rating": rating, "comments": comments}, errors


# --------------------------------------------------------------------------
# Query helpers (shared by dashboard, CSV export and JSON API)
# --------------------------------------------------------------------------
def build_filters(args):
    clauses, params = [], []
    q = (args.get("q") or "").strip()
    rating = args.get("rating", "")
    if q:
        clauses.append("(name LIKE ? OR email LIKE ? OR comments LIKE ?)")
        params += [f"%{q}%"] * 3
    if rating.isdigit() and int(rating) in RATING_LABELS:
        clauses.append("rating = ?")
        params.append(int(rating))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params, q, rating


def get_stats(db):
    row = db.execute("SELECT COUNT(*) AS total, AVG(rating) AS avg FROM Feedback").fetchone()
    total = row["total"]
    dist = {i: 0 for i in range(1, 6)}
    for r in db.execute("SELECT rating, COUNT(*) AS c FROM Feedback GROUP BY rating"):
        dist[r["rating"]] = r["c"]

    since = (datetime.now() - timedelta(days=13)).strftime("%Y-%m-%d")
    by_day = {
        r["d"]: (r["c"], r["a"])
        for r in db.execute(
            "SELECT date(date_submitted) AS d, COUNT(*) AS c, AVG(rating) AS a "
            "FROM Feedback WHERE date(date_submitted) >= ? GROUP BY d", (since,))
    }
    days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)]
    trend = {
        "labels": [d[5:] for d in days],
        "counts": [by_day.get(d, (0, None))[0] for d in days],
        "averages": [round(by_day[d][1], 2) if d in by_day else None for d in days],
    }
    positive = dist[4] + dist[5]
    return {
        "total": total,
        "average": round(row["avg"], 2) if row["avg"] is not None else 0,
        "satisfied_pct": round(100 * positive / total) if total else 0,
        "distribution": dist,
        "sentiment": {"Positive": positive, "Neutral": dist[3], "Negative": dist[1] + dist[2]},
        "trend": trend,
    }


# --------------------------------------------------------------------------
# Public routes
# --------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/submit-feedback", methods=["POST"])
def submit_feedback():
    wants_json = request.is_json or "application/json" in request.headers.get("Accept", "")
    data = request.get_json(silent=True) if request.is_json else request.form
    data = data or {}

    # Honeypot: real people never fill this hidden field.
    if data.get("website"):
        return jsonify(ok=True, message="Thank you!") if wants_json else redirect(url_for("index"))

    if rate_limited(request.remote_addr or "unknown"):
        msg = "Too many submissions. Please try again in a few minutes."
        if wants_json:
            return jsonify(ok=False, errors={"form": msg}), 429
        flash(msg, "danger")
        return redirect(url_for("index"))

    clean, errors = validate_feedback(data)
    if errors:
        if wants_json:
            return jsonify(ok=False, errors=errors), 400
        for message in errors.values():
            flash(message, "danger")
        return redirect(url_for("index"))

    db = get_db()
    db.execute(
        "INSERT INTO Feedback (name, email, rating, comments) VALUES (?, ?, ?, ?)",
        (clean["name"], clean["email"], clean["rating"], clean["comments"]),
    )
    db.commit()
    message = f"Thanks, {clean['name'].split()[0]}. Your feedback has been recorded."
    if wants_json:
        return jsonify(ok=True, message=message), 201
    flash(message, "success")
    return redirect(url_for("index"))


# --------------------------------------------------------------------------
# Admin routes
# --------------------------------------------------------------------------
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        check_csrf()
        user_ok = secrets.compare_digest(
            request.form.get("username", ""), app.config["ADMIN_USERNAME"])
        pass_ok = check_password_hash(app.config["ADMIN_PASSWORD_HASH"],
                                      request.form.get("password", ""))
        if user_ok and pass_ok:
            session.clear()
            session["admin"] = True
            return redirect(safe_next(request.args.get("next")) or url_for("admin_dashboard"))
        flash("Wrong username or password.", "danger")
    return render_template("login.html")


@app.route("/admin-logout", methods=["POST"])
def admin_logout():
    check_csrf()
    session.clear()
    flash("You are signed out.", "success")
    return redirect(url_for("index"))


@app.route("/admin-dashboard")
@login_required
def admin_dashboard():
    db = get_db()
    where, params, q, rating = build_filters(request.args)
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = app.config["PER_PAGE"]

    matched = db.execute(f"SELECT COUNT(*) FROM Feedback{where}", params).fetchone()[0]
    pages = max((matched + per_page - 1) // per_page, 1)
    page = min(page, pages)
    rows = db.execute(
        f"SELECT * FROM Feedback{where} ORDER BY datetime(date_submitted) DESC, id DESC "
        "LIMIT ? OFFSET ?", params + [per_page, (page - 1) * per_page]).fetchall()

    return render_template("admin.html", rows=rows, stats=get_stats(db), q=q, rating=rating,
                           page=page, pages=pages, matched=matched)


@app.route("/admin/delete/<int:feedback_id>", methods=["POST"])
@login_required
def delete_feedback(feedback_id):
    check_csrf()
    db = get_db()
    db.execute("DELETE FROM Feedback WHERE id = ?", (feedback_id,))
    db.commit()
    flash(f"Deleted feedback #{feedback_id}.", "success")
    return redirect(request.form.get("back") if safe_next(request.form.get("back"))
                    else url_for("admin_dashboard"))


def _csv_safe(value):
    """Stop spreadsheet formula injection when the CSV is opened in Excel."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@app.route("/export-csv")
@login_required
def export_csv():
    where, params, _q, _r = build_filters(request.args)
    rows = get_db().execute(
        f"SELECT * FROM Feedback{where} ORDER BY id", params).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "name", "email", "rating", "comments", "date_submitted"])
    for r in rows:
        writer.writerow([r["id"], _csv_safe(r["name"]), _csv_safe(r["email"]),
                         r["rating"], _csv_safe(r["comments"]), r["date_submitted"]])
    filename = f"feedback_{datetime.now():%Y%m%d_%H%M}.csv"
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


# --------------------------------------------------------------------------
# REST API
# --------------------------------------------------------------------------
@app.route("/api/feedback")
def api_feedback():
    key = app.config["API_KEY"]
    key_ok = bool(key) and secrets.compare_digest(request.headers.get("X-API-Key", ""), key)
    if not (session.get("admin") or key_ok):
        return jsonify(error="Authentication required (admin session or X-API-Key)."), 401
    db = get_db()
    where, params, _q, _r = build_filters(request.args)
    rows = db.execute(f"SELECT * FROM Feedback{where} ORDER BY id DESC", params).fetchall()
    stats = get_stats(db)
    return jsonify(
        count=len(rows),
        summary={"total": stats["total"], "average_rating": stats["average"],
                 "distribution": stats["distribution"]},
        feedback=[dict(r) for r in rows],
    )


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, message="That page does not exist."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=e.description), 400


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5000)))