# Find A Word — public pages, accounts & dashboard

Python · Flask · SQLite · HTML · CSS · JavaScript.
This is the **public / account half** of the Find A Word group project (Aptech eProject).

## Pages

| # | Page | Route | Template |
|---|---|---|---|
| 1 | Public homepage | `/` | `templates/home.html` |
| 2 | How to Play | `/how-to-play` | `templates/how_to_play.html` |
| 3 | Contact Us (saved to the DB) | `/contact` | `templates/contact.html` |
| 4 | Login | `/login` | `templates/login.html` |
| 5 | Sign Up | `/register` | `templates/register.html` |
| 6 | Forgot / reset password | `/forgot-password`, `/reset-password/<token>` | `forgot_password.html`, `reset_password.html` |
| 7 | Player dashboard | `/dashboard` | `templates/dashboard.html` |

Also: `POST /logout`, friendly 400/404 page (`error.html`).

## Run it locally (VS Code)

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py                     # http://127.0.0.1:5000
```

The SQLite database (`instance/findaword.db`) and a secret key are created automatically on first run.
Optional demo data (dev only, password `demo-pass-123`): `python seed_demo.py`
Tests: `python -m unittest discover -s tests -v`

## How it works

* **Accounts**: passwords hashed with Werkzeug, CSRF token on every POST, sessions in a signed cookie
  (`HttpOnly`, `SameSite=Lax`). "Remember me" keeps you signed in for 30 days; otherwise the session ends with the browser.
* **Login** accepts username *or* email. Open redirects via `?next=` are blocked.
* **Password reset**: signed token valid for 1 hour and single-use (it stops working once the password changes).
  There is no mail server yet, so the link is **printed in the terminal** (`[DEV] Password reset link ...`).
  To send real email, replace the `print(...)` in `forgot_password()` in `app.py`.
* **Dashboard** reads the `games` table: total score, games played, best score, words found, weekly delta,
  completion rate, XP/level (`levels.py`), global rank and the last 7 days of activity.
* **Homepage "Top Players"** is the same data, summed per player.

## Merging with the game half

Both halves were designed to merge without conflicts:

* `db.py`, `users` and `games` table definitions, CSRF handling, the `PLAYED` filter and the level formula are
  **identical** to the game module's, so there is one user system and one database.
* Route names match (`index`, `login`, `register`, `logout`, `dashboard`). The dashboard sidebar and homepage
  buttons link to the game module's routes by path: `/play`, `/game/<id>`, `/achievements`, `/leaderboard`,
  `/profile`, `/settings`. Until those exist they show the 404 page.
* To combine: copy this project's `templates/` (public_base, home, how_to_play, contact, login, register,
  forgot_password, reset_password, error, dashboard), `static/css/style.css` + `static/js/public.js` / `dashboard.js`
  (rename the CSS to `public.css` if the game module keeps its own `style.css`), the routes from `app.py`, and the
  `contact_messages` table from `schema.sql`.

## Project structure

```
app.py            Flask app: pages, auth, contact, reset, dashboard
db.py / schema.sql SQLite helper and tables (users, games, contact_messages)
levels.py         XP -> level / title maths
seed_demo.py      dev-only demo players and games
templates/        Jinja templates (public_base.html is the shared navbar/footer)
static/           css/style.css, js/public.js, js/dashboard.js
tests/            unittest suite (also run by GitHub Actions)
```
