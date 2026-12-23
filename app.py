"""Ali Akbar portfolio: Flask server.

Serves the website (index.html) and one small API:
  GET  /api/health   service and database status
  POST /api/contact  saves a contact-form message to the database

Database: PostgreSQL on Neon when DATABASE_URL is set (production on Render),
otherwise a local SQLite file (handy for testing on your own computer).

Run locally:   pip install -r requirements.txt  then  python app.py   -> http://127.0.0.1:5000
On Render:     gunicorn app:app
"""
import os
import re
import sqlite3
import time
import hashlib
import threading

from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = DATABASE_URL.startswith("postgres")
SQLITE_PATH = os.environ.get("SQLITE_PATH", os.path.join(HERE, "messages.db"))

GOALS = {"More sales", "More leads or calls", "More sign-ups", "A faster website", "Pinterest growth"}
BUDGETS = {"Not running ads yet", "Under $1,000", "$1,000 to $5,000", "$5,000 to $20,000", "Over $20,000"}
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024  # contact messages are small


# ------------------------------------------------------------------ database
def connect():
    if USE_PG:
        import psycopg2  # only needed in production
        return psycopg2.connect(DATABASE_URL, connect_timeout=10)
    return sqlite3.connect(SQLITE_PATH)


def run(sql, params=(), fetch=None):
    """Parameterised queries only. '?' placeholders are converted for PostgreSQL."""
    if USE_PG:
        sql = sql.replace("?", "%s")
    con = connect()
    try:
        cur = con.cursor()
        cur.execute(sql, params)
        rows = cur.fetchone() if fetch == "one" else cur.fetchall() if fetch == "all" else None
        con.commit()
        return rows
    finally:
        con.close()


_ready = False
_lock = threading.Lock()


def ensure_table():
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        if USE_PG:
            run("""CREATE TABLE IF NOT EXISTS messages (
                     id SERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, website TEXT,
                     goal TEXT, budget TEXT, message TEXT NOT NULL, ip_hash TEXT,
                     created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
        else:
            run("""CREATE TABLE IF NOT EXISTS messages (
                     id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL, website TEXT,
                     goal TEXT, budget TEXT, message TEXT NOT NULL, ip_hash TEXT,
                     created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        _ready = True


# ------------------------------------------------------------------ rate limit
_hits = {}


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or "unknown"


def limited(ip, limit=5, window=600):
    now = time.time()
    recent = [t for t in _hits.get(ip, []) if now - t < window]
    if len(recent) >= limit:
        _hits[ip] = recent
        return True
    recent.append(now)
    _hits[ip] = recent
    return False


# ------------------------------------------------------------------ security headers
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.after_request
def headers(resp):
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


# ------------------------------------------------------------------ routes
@app.get("/")
def home():
    return send_from_directory(HERE, "index.html")


IMG_DIR = os.path.join(HERE, "img")
IMG_RE = re.compile(r"^[a-z0-9-]{1,40}\.(webp|png|jpg)$")


@app.get("/img/<name>")
def image(name):
    """Screenshots shown on the Results and speed pages. Only plain file names from the img folder."""
    if not IMG_RE.match(name):
        return jsonify(ok=False, error="Not found."), 404
    resp = send_from_directory(IMG_DIR, name)
    resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


@app.get("/api/health")
def health():
    db = "PostgreSQL (Neon)" if USE_PG else "SQLite (local)"
    try:
        ensure_table()
        count = run("SELECT COUNT(*) FROM messages", fetch="one")[0]
        return jsonify(ok=True, database=db, database_connected=True, messages_stored=int(count))
    except Exception as e:  # report, never crash
        return jsonify(ok=False, database=db, database_connected=False, error=type(e).__name__), 503


@app.post("/api/contact")
def contact():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:100]
    email = str(data.get("email", "")).strip()[:200]
    website = str(data.get("website", "")).strip()[:300]
    goal = str(data.get("goal", "")).strip()
    budget = str(data.get("budget", "")).strip()
    message = str(data.get("message", "")).strip()

    errors = []
    if not name:
        errors.append("your name")
    if not EMAIL_RE.match(email):
        errors.append("a valid email")
    if not message:
        errors.append("a message")
    if errors:
        return jsonify(ok=False, error="Please add " + ", ".join(errors) + "."), 400
    if len(message) > 3000:
        return jsonify(ok=False, error="Please keep the message under 3,000 characters."), 400
    if goal not in GOALS:
        goal = ""
    if budget not in BUDGETS:
        budget = ""

    ip = client_ip()
    if limited(ip):
        return jsonify(ok=False, error="Too many messages from this connection. Please try again in a few minutes."), 429

    try:
        ensure_table()
        run("INSERT INTO messages (name, email, website, goal, budget, message, ip_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, email, website, goal, budget, message, hashlib.sha256(ip.encode()).hexdigest()[:16]))
    except Exception:
        return jsonify(ok=False, error="The message could not be saved right now. Please try again shortly."), 503
    return jsonify(ok=True, message=f"Thanks, {name}. Your message has been received and I will reply by email.")


@app.errorhandler(413)
def too_big(_):
    return jsonify(ok=False, error="That message is too large."), 413


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return jsonify(ok=False, error="Not found."), 404
    return send_from_directory(HERE, "index.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
