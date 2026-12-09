"""Find A Word - Flask application (routes, JSON API, auth).

Run:  python app.py        (or: flask --app app run --debug)
"""
import hmac
import json
import os
import random
import re
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path

from flask import (Flask, abort, g, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import achievements
from db import close_db, get_db, init_db
from game_logic import (DIFFICULTIES, HINT_PENALTY, TIME_BONUS_PER_SEC,
                        XP_PER_ACHIEVEMENT, calc_score, elapsed_seconds,
                        generate_puzzle, level_info, line_cells, mask_word,
                        word_points)
from icons import icon

app = Flask(__name__, instance_relative_config=True)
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
    FEEDBACK_URL=os.environ.get("FEEDBACK_URL", "#"),
)
app.teardown_appcontext(close_db)
with app.app_context():
    init_db()

PUBLIC_ENDPOINTS = {"login", "register", "static"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BADGE_TONE = {"vocabulary_champion": "amber", "speed_master": "purple", "perfect_round": "green",
              "word_explorer": "soft", "word_streak": "soft", "level_master": "navy"}


# ---------------------------------------------------------------- helpers
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def initials(name):
    parts = [p for p in re.split(r"[\s_]+", (name or "").strip()) if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def safe_next(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("dashboard")


@app.template_filter("num")
def fmt_num(value):
    return f"{int(value or 0):,}"


@app.template_filter("mmss")
def fmt_mmss(seconds):
    seconds = int(round(seconds or 0))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


@app.template_filter("pretty_date")
def fmt_date(value):
    dt = datetime.strptime(value[:10], "%Y-%m-%d")
    return f"{dt:%B} {dt.day}, {dt.year}"


app.jinja_env.filters["initials"] = initials


def player_summary(db, user):
    """Stats + level for the signed-in user (cached for the request)."""
    if "me" not in g:
        stats = achievements.compute_stats(db, user["id"])
        unlocked = db.execute("SELECT COUNT(*) FROM user_achievements WHERE user_id = ?",
                              (user["id"],)).fetchone()[0]
        info = level_info(stats["total_score"] + XP_PER_ACHIEVEMENT * unlocked)
        g.me = {**info, "stats": stats, "unlocked": unlocked,
                "initials": initials(user["full_name"] or user["username"])}
    return g.me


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
            if request.path.startswith("/api/"):
                return jsonify(error="Your session expired. Refresh the page and try again."), 400
            abort(400)

    if g.user is None and request.endpoint not in PUBLIC_ENDPOINTS and request.endpoint:
        if request.path.startswith("/api/"):
            return jsonify(error="Please sign in."), 401
        return redirect(url_for("login", next=request.path))


@app.context_processor
def inject_globals():
    ctx = {"csrf_token": csrf_token, "icon": icon}
    if g.get("user") is not None:
        ctx["current_user"] = g.user
        ctx["me"] = player_summary(get_db(), g.user)
    return ctx


@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/api/"):
        return jsonify(error="Not found."), 404
    return render_template("error.html", code=404, message="That page could not be found."), 404


@app.errorhandler(400)
def bad_request(_e):
    if request.path.startswith("/api/"):
        return jsonify(error="Bad request."), 400
    return render_template("error.html", code=400,
                           message="Your session expired. Go back and try again."), 400


# ------------------------------------------------------------------- auth
def validate_account(db, data, user_id=0):
    """Validate name/username/email. Returns (clean, errors)."""
    clean = {
        "full_name": (data.get("full_name") or "").strip(),
        "username": (data.get("username") or "").strip(),
        "email": (data.get("email") or "").strip(),
    }
    errors = {}
    if not 2 <= len(clean["full_name"]) <= 60:
        errors["full_name"] = "Enter your full name (2-60 characters)."
    if not USERNAME_RE.match(clean["username"]):
        errors["username"] = "3-20 characters: letters, numbers and underscores."
    elif db.execute("SELECT 1 FROM users WHERE username = ? COLLATE NOCASE AND id != ?",
                    (clean["username"], user_id)).fetchone():
        errors["username"] = "That username is taken."
    if not EMAIL_RE.match(clean["email"]):
        errors["email"] = "Enter a valid email address."
    elif db.execute("SELECT 1 FROM users WHERE email = ? COLLATE NOCASE AND id != ?",
                    (clean["email"], user_id)).fetchone():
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
            session.permanent = True
            return redirect(safe_next(request.args.get("next")))
        error = "Incorrect username/email or password."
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
        if not errors:
            cur = db.execute(
                "INSERT INTO users (full_name, username, email, password_hash) VALUES (?, ?, ?, ?)",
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


# ------------------------------------------------------------------ pages
@app.route("/")
def index():
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    db = get_db()
    recent = db.execute(
        f"""SELECT * FROM games WHERE user_id = ? AND {achievements.PLAYED}
            ORDER BY id DESC LIMIT 5""", (g.user["id"],)).fetchall()
    return render_template("dashboard.html", recent=recent, difficulties=DIFFICULTIES)


@app.route("/play")
def play():
    db = get_db()
    active = db.execute("SELECT * FROM games WHERE user_id = ? AND status = 'active' "
                        "ORDER BY id DESC LIMIT 1", (g.user["id"],)).fetchone()
    if active:
        active = sync_game(db, active)
        if active["status"] != "active":
            active = None
    return render_template("difficulty.html", difficulties=list(DIFFICULTIES.values()),
                           active=active)


def create_game(db, user_id, difficulty):
    cfg = DIFFICULTIES[difficulty]
    db.execute("UPDATE games SET status = 'abandoned' WHERE user_id = ? AND status = 'active'",
               (user_id,))
    grid, placements = generate_puzzle(difficulty)
    cur = db.execute(
        "INSERT INTO games (user_id, difficulty, grid, words_total, started_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, difficulty, grid, len(placements), time.time()))
    game_id = cur.lastrowid
    db.executemany(
        "INSERT INTO game_words (game_id, word, start_row, start_col, dir_row, dir_col) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(game_id, p["word"], p["row"], p["col"], p["dr"], p["dc"]) for p in placements])
    db.commit()
    return game_id


@app.post("/play/start")
def start_game():
    difficulty = request.form.get("difficulty", "")
    if difficulty not in DIFFICULTIES:
        abort(400)
    return redirect(url_for("game_page", game_id=create_game(get_db(), g.user["id"], difficulty)))


@app.get("/game/<int:game_id>")
def game_page(game_id):
    db = get_db()
    game = sync_game(db, load_game(db, game_id))
    if game["status"] != "active":
        return redirect(next_url(game))
    return render_template("gameplay.html", game=game, cfg=DIFFICULTIES[game["difficulty"]])


@app.get("/results/<int:game_id>")
def results(game_id):
    db = get_db()
    game = sync_game(db, load_game(db, game_id))
    if game["status"] == "active":
        return redirect(url_for("game_page", game_id=game_id))
    if game["status"] == "abandoned":
        return redirect(url_for("play"))
    cfg = DIFFICULTIES[game["difficulty"]]
    attempts = game["correct_submissions"] + game["wrong_submissions"]
    accuracy = round(game["correct_submissions"] / attempts * 100) if attempts else 100
    new_ach = [achievements.BY_ID[r["achievement_id"]] for r in db.execute(
        "SELECT achievement_id FROM user_achievements WHERE user_id = ? AND game_id = ? "
        "ORDER BY rowid", (g.user["id"], game_id))]
    remaining = max(0, cfg["time"] - (game["time_taken"] or 0))
    return render_template("results.html", game=game, cfg=cfg, accuracy=accuracy,
                           new_ach=new_ach, remaining=int(round(remaining)),
                           xp_bonus=XP_PER_ACHIEVEMENT)


@app.route("/achievements")
def achievements_page():
    db = get_db()
    items = achievements.get_all(db, g.user["id"], player_summary(db, g.user)["stats"])
    done = sum(1 for a in items if a["unlocked"])
    return render_template("achievements.html", items=items, done=done, total=len(items),
                           percent=round(done / len(items) * 100))


@app.route("/leaderboard")
def leaderboard():
    db = get_db()
    period = request.args.get("period", "weekly")
    if period not in ("daily", "weekly", "all"):
        period = "weekly"
    clause = {"daily": "AND date(g.finished_at) = date('now')",
              "weekly": "AND g.finished_at >= datetime('now', '-7 days')",
              "all": ""}[period]
    rows = [dict(r) for r in db.execute(
        f"""SELECT u.id, u.username, u.full_name, COUNT(g.id) AS games, SUM(g.score) AS total,
                   (SELECT a.achievement_id FROM user_achievements a WHERE a.user_id = u.id
                     ORDER BY a.unlocked_at DESC, a.rowid DESC LIMIT 1) AS badge
              FROM users u JOIN games g ON g.user_id = u.id AND g.status IN ('completed', 'timeout')
              {clause}
              GROUP BY u.id ORDER BY total DESC, games ASC, u.id ASC""")]
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
        row["is_me"] = row["id"] == g.user["id"]
        row["badge_name"] = achievements.BY_ID[row["badge"]]["name"] if row["badge"] else "Rookie"
        row["badge_tone"] = BADGE_TONE.get(row["badge"], "grey")
    table = rows[:10]
    me_row = next((r for r in rows if r["is_me"]), None)
    if me_row and me_row not in table:
        table.append(me_row)
    return render_template("leaderboard.html", period=period, top3=rows[:3], table=table)


@app.route("/profile")
def profile():
    stats = player_summary(get_db(), g.user)["stats"]
    return render_template("profile.html", stats=stats, feedback_url=app.config["FEEDBACK_URL"])


@app.route("/settings")
def settings():
    return render_template("settings.html")


@app.post("/api/settings")
def api_settings():
    db = get_db()
    data = request.get_json(silent=True) or {}
    clean, errors = validate_account(db, data, g.user["id"])
    theme = data.get("theme", g.user["theme"])
    if theme not in ("light", "dark"):
        theme = "light"

    new_hash = g.user["password_hash"]
    new_pw = data.get("new_password") or ""
    if new_pw or data.get("current_password") or data.get("confirm_password"):
        if not check_password_hash(g.user["password_hash"], data.get("current_password") or ""):
            errors["current_password"] = "Current password is incorrect."
        if len(new_pw) < 8:
            errors["new_password"] = "Minimum 8 characters."
        if new_pw != (data.get("confirm_password") or ""):
            errors["confirm_password"] = "Passwords do not match."
        if not errors:
            new_hash = generate_password_hash(new_pw)
    if errors:
        return jsonify(ok=False, errors=errors), 400

    db.execute(
        """UPDATE users SET full_name = ?, username = ?, email = ?, password_hash = ?, theme = ?,
                  sound_effects = ?, notify_daily = ?, notify_rank = ? WHERE id = ?""",
        (clean["full_name"], clean["username"], clean["email"], new_hash, theme,
         int(bool(data.get("sound_effects"))), int(bool(data.get("notify_daily"))),
         int(bool(data.get("notify_rank"))), g.user["id"]))
    db.commit()
    return jsonify(ok=True, username=clean["username"], full_name=clean["full_name"],
                   theme=theme, sound=bool(data.get("sound_effects")),
                   initials=initials(clean["full_name"]))


# -------------------------------------------------------------- game API
def load_game(db, game_id):
    game = db.execute("SELECT * FROM games WHERE id = ? AND user_id = ?",
                      (game_id, g.user["id"])).fetchone()
    if game is None:
        abort(404)
    return game


def next_url(game):
    if game["status"] in ("completed", "timeout"):
        return url_for("results", game_id=game["id"])
    return url_for("play")


def finalize(db, game, status):
    """End a game as 'completed' or 'timeout', score it and unlock achievements."""
    cfg = DIFFICULTIES[game["difficulty"]]
    now = time.time()
    if status == "completed":
        taken = min(elapsed_seconds(game, now), cfg["time"])
        bonus = int(max(0, cfg["time"] - taken) * TIME_BONUS_PER_SEC)
        finished = datetime.utcfromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S")
    else:
        taken = cfg["time"]
        bonus = 0
        expiry = game["started_at"] + game["paused_total"] + cfg["time"]
        finished = datetime.utcfromtimestamp(min(now, expiry)).strftime("%Y-%m-%d %H:%M:%S")
    score = calc_score(game["word_points"], bonus, game["hints_used"], game["wrong_submissions"])
    db.execute("""UPDATE games SET status = ?, time_taken = ?, time_bonus = ?, score = ?,
                         paused_at = NULL, finished_at = ? WHERE id = ?""",
               (status, taken, bonus, score, finished, game["id"]))
    achievements.unlock_new(db, game["user_id"], game["id"])
    db.commit()
    return db.execute("SELECT * FROM games WHERE id = ?", (game["id"],)).fetchone()


def sync_game(db, game):
    """If the clock ran out while nobody was looking, close the game as a timeout."""
    if game["status"] == "active" and not game["paused_at"]:
        cfg = DIFFICULTIES[game["difficulty"]]
        if elapsed_seconds(game, time.time()) >= cfg["time"]:
            return finalize(db, game, "timeout")
    return game


def summary(game):
    cfg = DIFFICULTIES[game["difficulty"]]
    return {"score": game["score"], "found": game["words_found"], "total": game["words_total"],
            "streak": game["streak"], "hints_left": cfg["hints"] - game["hints_used"],
            "status": game["status"]}


def require_active(db, game_id):
    """Load the game for an action; returns (game, error_response)."""
    game = sync_game(db, load_game(db, game_id))
    if game["status"] != "active":
        return game, (jsonify(status=game["status"], timeout=game["status"] == "timeout",
                              redirect=next_url(game)), 200)
    return game, None


@app.get("/api/game/<int:game_id>/state")
def api_state(game_id):
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    cfg = DIFFICULTIES[game["difficulty"]]
    n = cfg["grid"]
    words = db.execute("SELECT * FROM game_words WHERE game_id = ? ORDER BY id", (game_id,)).fetchall()
    return jsonify(
        **summary(game), difficulty=game["difficulty"], label=cfg["label"], size=n,
        grid=[list(game["grid"][r * n:(r + 1) * n]) for r in range(n)],
        words=[{"id": w["id"], "length": len(w["word"]), "pattern": mask_word(w["word"]),
                "found": bool(w["found"]), "word": w["word"] if w["found"] else None,
                "cells": json.loads(w["found_cells"]) if w["found"] else None} for w in words],
        remaining=max(0.0, cfg["time"] - elapsed_seconds(game, time.time())),
        paused=bool(game["paused_at"]), time_limit=cfg["time"])


@app.post("/api/game/<int:game_id>/submit")
def api_submit(game_id):
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    if game["paused_at"]:
        return jsonify(error="The game is paused."), 409
    cfg = DIFFICULTIES[game["difficulty"]]
    n = cfg["grid"]
    data = request.get_json(silent=True) or {}
    cells = line_cells(data.get("start"), data.get("end"), n)
    if not cells or len(cells) < 3:
        return jsonify(error="Select at least 3 letters in a straight line."), 400

    letters = "".join(game["grid"][r * n + c] for r, c in cells)
    words = db.execute("SELECT * FROM game_words WHERE game_id = ? AND found = 0", (game_id,)).fetchall()
    match = next((w for w in words if w["word"] in (letters, letters[::-1])), None)

    if match is None:
        db.execute("""UPDATE games SET wrong_submissions = wrong_submissions + 1, streak = 0,
                             score = ? WHERE id = ?""",
                   (calc_score(game["word_points"], 0, game["hints_used"],
                               game["wrong_submissions"] + 1), game_id))
        db.commit()
        game = db.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
        return jsonify(correct=False, **summary(game))

    streak = game["streak"] + 1
    points = word_points(match["word"], game["difficulty"], streak)
    word_total = game["word_points"] + points
    found = game["words_found"] + 1
    db.execute("UPDATE game_words SET found = 1, found_cells = ? WHERE id = ?",
               (json.dumps(cells), match["id"]))
    db.execute("""UPDATE games SET words_found = ?, word_points = ?, correct_submissions =
                         correct_submissions + 1, streak = ?, best_streak = MAX(best_streak, ?),
                         score = ? WHERE id = ?""",
               (found, word_total, streak, streak,
                calc_score(word_total, 0, game["hints_used"], game["wrong_submissions"]), game_id))
    db.commit()
    game = db.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    finished = found == game["words_total"]
    if finished:
        game = finalize(db, game, "completed")
    return jsonify(correct=True, word=match["word"], points=points, cells=cells,
                   word_id=match["id"], finished=finished,
                   redirect=url_for("results", game_id=game_id) if finished else None,
                   **summary(game))


@app.post("/api/game/<int:game_id>/hint")
def api_hint(game_id):
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    if game["paused_at"]:
        return jsonify(error="The game is paused."), 409
    cfg = DIFFICULTIES[game["difficulty"]]
    if game["hints_used"] >= cfg["hints"]:
        return jsonify(error="No hints left."), 400
    words = db.execute("SELECT * FROM game_words WHERE game_id = ? AND found = 0", (game_id,)).fetchall()
    target = random.choice(words)
    db.execute("UPDATE games SET hints_used = hints_used + 1, score = ? WHERE id = ?",
               (calc_score(game["word_points"], 0, game["hints_used"] + 1,
                           game["wrong_submissions"]), game_id))
    db.commit()
    game = db.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    return jsonify(cell=[target["start_row"], target["start_col"]], length=len(target["word"]),
                   penalty=HINT_PENALTY, **summary(game))


@app.post("/api/game/<int:game_id>/pause")
def api_pause(game_id):
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    if not game["paused_at"]:
        db.execute("UPDATE games SET paused_at = ? WHERE id = ?", (time.time(), game_id))
        db.commit()
        game = db.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    cfg = DIFFICULTIES[game["difficulty"]]
    return jsonify(paused=True, remaining=max(0.0, cfg["time"] - elapsed_seconds(game, time.time())))


@app.post("/api/game/<int:game_id>/resume")
def api_resume(game_id):
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    if game["paused_at"]:
        db.execute("UPDATE games SET paused_total = paused_total + ?, paused_at = NULL WHERE id = ?",
                   (time.time() - game["paused_at"], game_id))
        db.commit()
        game = db.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    cfg = DIFFICULTIES[game["difficulty"]]
    return jsonify(paused=False, remaining=max(0.0, cfg["time"] - elapsed_seconds(game, time.time())))


@app.post("/api/game/<int:game_id>/timeout")
def api_timeout(game_id):
    """The browser clock hit zero; the server double-checks before ending the game."""
    db = get_db()
    game, ended = require_active(db, game_id)
    if ended:
        return ended
    cfg = DIFFICULTIES[game["difficulty"]]
    remaining = cfg["time"] - elapsed_seconds(game, time.time())
    if remaining <= 2:
        game = finalize(db, game, "timeout")
        return jsonify(status="timeout", timeout=True, redirect=next_url(game))
    return jsonify(status="active", remaining=remaining)


@app.post("/api/game/<int:game_id>/abandon")
def api_abandon(game_id):
    db = get_db()
    game = load_game(db, game_id)
    if game["status"] == "active":
        db.execute("UPDATE games SET status = 'abandoned' WHERE id = ?", (game_id,))
        db.commit()
    return jsonify(redirect=url_for("play"))


@app.post("/api/game/<int:game_id>/restart")
def api_restart(game_id):
    db = get_db()
    game = load_game(db, game_id)
    new_id = create_game(db, g.user["id"], game["difficulty"])
    return jsonify(redirect=url_for("game_page", game_id=new_id))


if __name__ == "__main__":
    app.run(debug=True)
