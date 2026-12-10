"""DEV ONLY: add demo players + finished games so the homepage board and dashboard look populated.
   python seed_demo.py     (demo password: demo-pass-123)"""
import random
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from app import app

PLAYERS = [("Maya Lin", "MayaLin_Edu", 68), ("Lexi Master", "LexiMaster_99", 90),
           ("Word Smith", "WordSmith_K", 55), ("Devon Reads", "DevonReads", 48)]
WORDS = {"easy": 4, "medium": 6, "hard": 6}
BASE = {"easy": (180, 420), "medium": (500, 900), "hard": (900, 1950)}


def main():
    rnd = random.Random(7)
    now = datetime.now(timezone.utc)
    with sqlite3.connect(app.config["DATABASE"]) as db:
        for full, username, n in PLAYERS:
            if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                continue
            uid = db.execute("INSERT INTO users (full_name, username, email, password_hash) VALUES (?, ?, ?, ?)",
                             (full, username, f"{username.lower()}@findaword.edu",
                              generate_password_hash("demo-pass-123"))).lastrowid
            for i in range(n):
                diff = rnd.choice(list(WORDS))
                total, done = WORDS[diff], rnd.random() < 0.91
                found = total if done else rnd.randint(1, total - 1)
                when = now - timedelta(days=rnd.choice([0, 1, 2, 3, 5, 9, 20, 40]), hours=rnd.randint(0, 20))
                lo, hi = BASE[diff]
                db.execute("""INSERT INTO games (user_id, difficulty, grid, status, words_total, words_found, score,
                              time_taken, started_at, created_at, finished_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                           (uid, diff, "A" * 25, "completed" if done else "timeout", total, found,
                            rnd.randint(lo, hi) * found // total, rnd.randint(95, 290),
                            time.time(), when.strftime("%Y-%m-%d %H:%M:%S"), when.strftime("%Y-%m-%d %H:%M:%S")))
        db.commit()
    print("Seeded demo players (password: demo-pass-123)")


if __name__ == "__main__":
    main()
