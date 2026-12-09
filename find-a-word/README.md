# Find A Word

A word-search puzzle game built with **Python · Flask · SQLite · HTML · CSS · JavaScript**.
Find hidden words in a letter grid before the timer runs out, earn points, unlock badges and climb the leaderboard.

## Pages

| Page | Route | Template |
|---|---|---|
| 1. Choose difficulty | `/play` | `templates/difficulty.html` |
| 2. Word puzzle gameplay | `/game/<id>` | `templates/gameplay.html` (+ `static/js/game.js`) |
| 3. Game results | `/results/<id>` | `templates/results.html` |
| 4. My achievements | `/achievements` | `templates/achievements.html` |
| 5. Leaderboard (Daily / Weekly / All Time) | `/leaderboard?period=` | `templates/leaderboard.html` |
| 6. My profile | `/profile` | `templates/profile.html` |
| 7. Player settings | `/settings` | `templates/settings.html` (+ `static/js/settings.js`) |

Supporting pages so the sidebar works end to end: `/login`, `/register`, `POST /logout` and a **placeholder** `/dashboard`
(`templates/dashboard.html`). Replace these with your team's real versions when you connect the rest of the code.

## Run it locally (VS Code)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                      # http://127.0.0.1:5000
```

The SQLite database (`instance/findaword.db`) and a secret key are created automatically on first run.
Open `/register`, create an account and play.

Optional: `python seed_demo.py` adds fake players so the leaderboard looks populated (**dev only**, password `demo-pass-123`).
Tests: `python -m unittest discover -s tests -v`.

## How the game works

| Level | Grid | Word length | Words | Time | Hints | Pts / letter |
|---|---|---|---|---|---|---|
| Easy | 5 × 5 | 3–5 | 4 | 05:00 | 5 | 20 |
| Medium | 8 × 8 | 5–8 | 6 | 03:30 | 3 | 30 |
| Hard | 10 × 10 | 7–10 | 6 | 02:30 | 1 | 40 |

* Select letters by **clicking** the first and last tile or by **dragging** across them (touch works too), then press **Submit Word**.
* Medium words can also run diagonally; Hard words run in all 8 directions (including backwards).
* Scoring: `letters × pts/letter` + streak bonus (10 per consecutive word, max 50), + 2 pts per second left when every word is found, − 25 per hint, − 10 per wrong submission.
* The server owns the puzzle: the browser never receives the answers, the clock is checked server-side, and pausing hides the grid.
* XP = total score + 200 per badge; `Level = 1 + floor(sqrt(XP / 180))`.

Tuning knobs live in `game_logic.py` (`DIFFICULTIES`, scoring constants); badges in `achievements.py`; the word bank in `words.py`.

## Project structure

```
app.py            Flask app: pages, auth, JSON API
db.py / schema.sql SQLite connection helper and tables
game_logic.py     difficulty config, puzzle generator, scoring, levels
achievements.py   badge definitions, progress, unlocking
words.py          word bank
icons.py          inline SVG icons used in templates
templates/        Jinja pages (base.html holds the sidebar layout)
static/css/       style.css (design tokens at the top, light + dark themes)
static/js/        app.js (shared), game.js, settings.js, results.js
tests/            end-to-end tests
seed_demo.py      optional demo data
```

## Integration notes

* **Auth** is a minimal session login (`users` table, hashed passwords, CSRF protection). If your team already has auth, keep `g.user` populated in `load_user_and_check_csrf()` in `app.py` and delete the login/register routes.
* **Placeholders to wire up:** the Dashboard page, the profile "Submit Feedback" link (set the `FEEDBACK_URL` env var), and the bell button (currently shows a toast).
* "Daily reminders" and "rank alerts" in Settings are stored preferences only; no notifications are sent yet.
* Avatars are generated initials (no image upload).
* Set `SECRET_KEY` in the environment for production; otherwise one is generated in `instance/secret.key`. Run behind a real WSGI server (e.g. `gunicorn app:app`) rather than `app.run(debug=True)`.
* Fonts (Rubik, JetBrains Mono) load from Google Fonts and fall back to system fonts when offline.
