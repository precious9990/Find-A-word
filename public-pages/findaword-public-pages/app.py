"""Find A Word: public pages, accounts and player dashboard.   Run:  python app.py"""
import hmac
import os
import re
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from db import close_db, get_db, init_db
from levels import level_info

app = Flask(__name__)
Path(app.instance_path).mkdir(parents=True, exist_ok=True)


def _load_secret_key():
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    key_file = Path(app.instance_path) / "secret.key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
    return key_file.read_text().strip()


app.config.update(
    SECRET_KEY=_load_secret_key(),
    DATABASE=os.environ.get("FINDAWORD_DB", str(Path(app.instance_path) / "findaword.db")),
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_HTTPONLY=True,
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)
app.teardown_appcontext(close_db)
with app.app_context():
    init_db()

PUBLIC_ENDPOINTS = {"index", "how_to_play", "contact", "forgot_password", "reset_password",
                    "login", "register", "static"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PLAYED = "status IN ('completed', 'timeout')"   # same definition as the game module
RESET_MAX_AGE = 3600


# ---------------------------------------------------------------- helpers
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@app.template_filter("num")
def fmt_num(value):
    return f"{int(value or 0):,}"


@app.template_filter("mmss")
def fmt_mmss(seconds):
    seconds = int(round(seconds or 0))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


@app.template_filter("initials")
def initials(name):
    parts = [p for p in re.split(r"[\s_]+", (name or "").strip()) if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def safe_next(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("dashboard")


def make_reset_token(user):
    """Signed, expiring token. It embeds a slice of the password hash, so it dies once used."""
    return _reset_serializer().dumps({"id": user["id"], "h": user["password_hash"][-10:]})


def _reset_serializer():
    return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="pw-reset")


def user_from_reset_token(token):
    try:
        data = _reset_serializer().loads(token, max_age=RESET_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (data["id"],)).fetchone()
    return user if user and user["password_hash"][-10:] == data["h"] else None


@app.before_request
def load_user_and_check_csrf():
    uid = session.get("user_id")
    g.user = None
    if uid:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if g.user is None:
            session.pop("user_id", None)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        expected = session.get("csrf", "")
        if not expected or not hmac.compare_digest(str(sent), expected):
            abort(400)
    if g.user is None and request.endpoint and request.endpoint not in PUBLIC_ENDPOINTS:
        return redirect(url_for("login", next=request.path))


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


@app.context_processor
def inject_globals():
    return {"csrf_token": csrf_token, "current_user": g.get("user")}


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(400)
def bad_request(_e):
    return render_template("error.html", code=400,
                           message="Your session expired. Go back, refresh the page and try again."), 400


# ----------------------------------------------------------- public pages
@app.route("/")
def index():
    top = get_db().execute(
        f"""SELECT u.username, SUM(g.score) AS score FROM games g JOIN users u ON u.id = g.user_id
            WHERE {PLAYED} GROUP BY u.id ORDER BY score DESC LIMIT 4""").fetchall()
    return render_template("home.html", top=top)


@app.route("/how-to-play")
def how_to_play():
    return render_template("how_to_play.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    errors, values = {}, {}
    if request.method == "POST":
        values = {k: (request.form.get(k) or "").strip() for k in ("name", "email", "subject", "message")}
        if not values["name"]:
            errors["name"] = "Please enter your name."
        if not EMAIL_RE.match(values["email"]):
            errors["email"] = "Enter a valid email address."
        if not values["subject"]:
            errors["subject"] = "Please add a subject."
        if len(values["message"]) < 10:
            errors["message"] = "Message must be at least 10 characters."
        if not errors:
            db = get_db()
            db.execute("INSERT INTO contact_messages (name, email, subject, message) VALUES (?, ?, ?, ?)",
                       (values["name"][:80], values["email"][:120], values["subject"][:150], values["message"][:3000]))
            db.commit()
            return redirect(url_for("contact", sent=1))
    return render_template("contact.html", errors=errors, values=values, sent=request.args.get("sent"))


# ------------------------------------------------------------------- auth
def validate_account(db, data):
    clean = {"full_name": (data.get("full_name") or "").strip(),
             "username": (data.get("username") or "").strip(),
             "email": (data.get("email") or "").strip()}
    errors = {}
    if not 2 <= len(clean["full_name"]) <= 60:
        errors["full_name"] = "Enter your full name (2-60 characters)."
    if not USERNAME_RE.match(clean["username"]):
        errors["username"] = "3-20 characters: letters, numbers and underscores."
    elif db.execute("SELECT 1 FROM users WHERE username = ? COLLATE NOCASE", (clean["username"],)).fetchone():
        errors["username"] = "That username is taken."
    if not EMAIL_RE.match(clean["email"]):
        errors["email"] = "Enter a valid email address."
    elif db.execute("SELECT 1 FROM users WHERE email = ? COLLATE NOCASE", (clean["email"],)).fetchone():
        errors["email"] = "That email is already registered."
    return clean, errors


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    error = None
    if request.method == "POST":
        ident = request.form.get("identifier", "").strip()
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE OR email = ? COLLATE NOCASE",
            (ident, ident)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = bool(request.form.get("remember"))   # "Remember me"
            return redirect(safe_next(request.args.get("next")))
        error = "Invalid email/username or password."
    return render_template("login.html", error=error)


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    errors, values = {}, {}
    if request.method == "POST":
        db = get_db()
        values, errors = validate_account(db, request.form)
        password = request.form.get("password", "")
        if len(password) < 8:
            errors["password"] = "Minimum 8 characters."
        elif password != request.form.get("confirm", ""):
            errors["confirm"] = "Passwords do not match."
        if not errors:
            cur = db.execute("INSERT INTO users (full_name, username, email, password_hash) VALUES (?, ?, ?, ?)",
                             (values["full_name"], values["username"], values["email"],
                              generate_password_hash(password)))
            db.commit()
            session.clear()
            session["user_id"] = cur.lastrowid
            session.permanent = True
            return redirect(url_for("dashboard"))
    return render_template("register.html", errors=errors, values=values)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    sent = error = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip()
        if not EMAIL_RE.match(email):
            error = "Enter a valid email address."
        else:
            user = get_db().execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
            if user:  # TODO: send by email. For now the link prints in the terminal.
                link = url_for("reset_password", token=make_reset_token(user), _external=True)
                print(f"\n[DEV] Password reset link for {email}:\n{link}\n")
            sent = email   # same answer either way, so emails can't be probed
    return render_template("forgot_password.html", sent=sent, error=error)


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = user_from_reset_token(token)
    if user is None:
        return render_template("reset_password.html", invalid=True), 400
    error = None
    if request.method == "POST":
        pw = request.form.get("password", "")
        if len(pw) < 8:
            error = "Minimum 8 characters."
        elif pw != request.form.get("confirm", ""):
            error = "Passwords do not match."
        else:
            db = get_db()
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(pw), user["id"]))
            db.commit()
            return redirect(url_for("login"))
    return render_template("reset_password.html", error=error)


# -------------------------------------------------------------- dashboard
@app.route("/dashboard")
def dashboard():
    db, uid = get_db(), g.user["id"]
    s = db.execute(
        f"""SELECT COUNT(*) AS games_played, COALESCE(SUM(score), 0) AS total_score,
                   COALESCE(MAX(score), 0) AS best_score, COALESCE(SUM(words_found), 0) AS words_found,
                   COALESCE(SUM(status = 'completed'), 0) AS completed,
                   COALESCE(SUM(CASE WHEN finished_at >= datetime('now', '-7 days') THEN score END), 0) AS week_score,
                   COALESCE(SUM(CASE WHEN date(finished_at) = date('now') THEN words_found END), 0) AS words_today
              FROM games WHERE user_id = ? AND {PLAYED}""", (uid,)).fetchone()
    best = db.execute(f"SELECT difficulty, time_taken FROM games WHERE user_id = ? AND {PLAYED} "
                      "ORDER BY score DESC LIMIT 1", (uid,)).fetchone()
    recent = db.execute(f"SELECT * FROM games WHERE user_id = ? AND {PLAYED} "
                        "AND finished_at >= datetime('now', '-7 days') ORDER BY id DESC LIMIT 4", (uid,)).fetchall()
    active = db.execute("SELECT id, difficulty, words_found, words_total FROM games "
                        "WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    rank = 1 + db.execute(
        f"""SELECT COUNT(*) FROM (SELECT SUM(score) AS t FROM games WHERE {PLAYED} GROUP BY user_id)
            WHERE t > ?""", (s["total_score"],)).fetchone()[0]
    completion = round(100 * s["completed"] / s["games_played"]) if s["games_played"] else 0
    return render_template("dashboard.html", s=s, best=best, recent=recent, active=active, rank=rank,
                           completion=completion, lv=level_info(s["total_score"]),
                           first_name=g.user["full_name"].split()[0])


if __name__ == "__main__":
    app.run(debug=True)
