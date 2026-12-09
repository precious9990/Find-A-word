"""Optional DEV-ONLY script: fills the database with demo players so the leaderboard looks alive.

    python seed_demo.py

Creates a few fake players (password for all: demo-pass-123) with random finished games.
Never run this against a real/production database.
"""
import random
import sqlite3
import time
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from app import app
from game_logic import DIFFICULTIES

PLAYERS = [  # username, full name, games, badge (achievement id or None)
    ("LexiMaster_99", "Lexi Master", 84, "vocabulary_champion"),
    ("WordSmith_K", "Kemi Smith", 61, "perfect_round"),
    ("DevonReads", "Devon Reads", 54, "word_explorer"),
    ("Aria_Puzzle", "Aria Puzzle", 49, "word_streak"),
    ("SpeedyTunde", "Tunde Bello", 30, "speed_master"),
    ("NewbieNgozi", "Ngozi Eze", 3, None),
]


def main():
    rng = random.Random(7)
    now = datetime.utcnow()
    with app.app_context():
        db = sqlite3.connect(app.config["DATABASE"])
        pw = generate_password_hash("demo-pass-123")
        for username, full, games, badge in PLAYERS:
            if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                continue
            uid = db.execute(
                "INSERT INTO users (full_name, username, email, password_hash) VALUES (?, ?, ?, ?)",
                (full, username, f"{username.lower()}@example.com", pw)).lastrowid
            for _ in range(games):
                diff = rng.choice(list(DIFFICULTIES))
                cfg = DIFFICULTIES[diff]
                found = rng.randint(max(1, cfg["words"] - 2), cfg["words"])
                done = found == cfg["words"]
                score = int(found * cfg["per_letter"] * rng.uniform(5, 8) + (rng.randint(10, 120) * 2 if done else 0))
                finished = (now - timedelta(hours=rng.randint(0, 24 * 20))).strftime("%Y-%m-%d %H:%M:%S")
                db.execute(
                    """INSERT INTO games (user_id, difficulty, grid, status, words_total, words_found,
                              word_points, score, correct_submissions, started_at, time_taken, finished_at)
                       VALUES (?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (uid, diff, "completed" if done else "timeout", cfg["words"], found, score, score,
                     found, time.time(), rng.randint(60, cfg["time"]), finished))
            if badge:
                db.execute("INSERT INTO user_achievements (user_id, achievement_id) VALUES (?, ?)", (uid, badge))
        db.commit()
        db.close()
    print("Demo players added. Log in as any of them with password: demo-pass-123")


if __name__ == "__main__":
    main()
