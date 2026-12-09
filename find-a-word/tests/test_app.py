"""End-to-end tests using Flask's test client.  Run:  python -m unittest discover -s tests -v"""
import os
import re
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_tmp = tempfile.mkdtemp()
os.environ["FINDAWORD_DB"] = os.path.join(_tmp, "test.db")

import app as app_module  # noqa: E402  (needs the env var above)
from game_logic import DIFFICULTIES  # noqa: E402

app = app_module.app
app.config["TESTING"] = True


def csrf_from(client):
    html = client.get("/login").get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def register(client, username="maya_lin", email="maya@example.com"):
    token = csrf_from(client)
    return client.post("/register", data={
        "csrf_token": token, "full_name": "Maya Lin", "username": username,
        "email": email, "password": "supersecret1"}, follow_redirects=False)


class FindAWordTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with sqlite3.connect(app.config["DATABASE"]) as db:
            for table in ("user_achievements", "game_words", "games", "users"):
                db.execute(f"DELETE FROM {table}")

    def token(self):
        return re.search(r'name="csrf-token" content="([^"]+)"',
                         self.client.get("/settings").get_data(as_text=True)).group(1)

    def api(self, path, payload=None, method="post"):
        fn = getattr(self.client, method)
        kwargs = {"headers": {"X-CSRF-Token": self.token()}}
        if method == "post":
            kwargs["json"] = payload or {}
        return fn(path, **kwargs)

    def solve(self, game_id, difficulty, words_to_solve=None):
        """Submit the true positions of words straight from the database."""
        with sqlite3.connect(app.config["DATABASE"]) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM game_words WHERE game_id = ? AND found = 0 ORDER BY id",
                              (game_id,)).fetchall()
        last = None
        for w in rows[:words_to_solve]:
            n = len(w["word"]) - 1
            last = self.api(f"/api/game/{game_id}/submit", {
                "start": [w["start_row"], w["start_col"]],
                "end": [w["start_row"] + w["dir_row"] * n, w["start_col"] + w["dir_col"] * n]})
            self.assertEqual(last.status_code, 200)
            self.assertTrue(last.get_json()["correct"])
        return last

    def start(self, difficulty="medium"):
        resp = self.client.post("/play/start", data={"csrf_token": self.token(), "difficulty": difficulty})
        self.assertEqual(resp.status_code, 302)
        return int(resp.headers["Location"].rsplit("/", 1)[1])

    # ---- auth ----
    def test_pages_require_login(self):
        for path in ("/dashboard", "/play", "/achievements", "/leaderboard", "/profile", "/settings"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/login", r.headers["Location"])

    def test_register_login_logout(self):
        self.assertEqual(register(self.client).status_code, 302)
        for path in ("/dashboard", "/play", "/achievements", "/leaderboard", "/profile", "/settings"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.client.post("/logout", data={"csrf_token": self.token()})
        self.assertEqual(self.client.get("/profile").status_code, 302)
        token = csrf_from(self.client)
        ok = self.client.post("/login", data={"csrf_token": token, "identifier": "MAYA@example.com",
                                              "password": "supersecret1"})
        self.assertEqual(ok.status_code, 302)

    def test_csrf_blocks_forged_post(self):
        register(self.client)
        self.assertEqual(self.client.post("/play/start", data={"difficulty": "easy"}).status_code, 400)

    # ---- game flow ----
    def test_every_difficulty_full_game(self):
        register(self.client)
        for diff in DIFFICULTIES:
            gid = self.start(diff)
            state = self.api(f"/api/game/{gid}/state", method="get").get_json()
            self.assertEqual(state["size"], DIFFICULTIES[diff]["grid"])
            self.assertEqual(len(state["words"]), DIFFICULTIES[diff]["words"])
            self.assertTrue(all(w["word"] is None for w in state["words"]))  # answers not leaked
            last = self.solve(gid, diff).get_json()
            self.assertTrue(last["finished"])
            page = self.client.get(f"/results/{gid}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Game Completed!", page.get_data(as_text=True))

    def test_wrong_guess_resets_streak_and_scores(self):
        register(self.client)
        gid = self.start("easy")
        bad = self.api(f"/api/game/{gid}/submit", {"start": [0, 0], "end": [0, 2]}).get_json()
        if not bad["correct"]:                      # (a random 3-letter line could match a word)
            self.assertEqual(bad["streak"], 0)
        self.assertEqual(self.api(f"/api/game/{gid}/submit", {"start": [0, 0], "end": [1, 2]}).status_code, 400)

    def test_hint_limit_and_pause(self):
        register(self.client)
        gid = self.start("hard")                    # 1 hint
        self.assertEqual(self.api(f"/api/game/{gid}/hint").status_code, 200)
        self.assertEqual(self.api(f"/api/game/{gid}/hint").status_code, 400)
        self.assertTrue(self.api(f"/api/game/{gid}/pause").get_json()["paused"])
        self.assertEqual(self.api(f"/api/game/{gid}/submit", {"start": [0, 0], "end": [0, 3]}).status_code, 409)
        self.assertFalse(self.api(f"/api/game/{gid}/resume").get_json()["paused"])

    def test_timeout_and_early_timeout_rejected(self):
        register(self.client)
        gid = self.start("easy")
        early = self.api(f"/api/game/{gid}/timeout").get_json()
        self.assertEqual(early["status"], "active")           # clock has not actually run out
        with sqlite3.connect(app.config["DATABASE"]) as db:
            db.execute("UPDATE games SET started_at = started_at - 10000 WHERE id = ?", (gid,))
        done = self.api(f"/api/game/{gid}/state", method="get").get_json()
        self.assertEqual(done["status"], "timeout")
        self.assertIn("Time&#39;s Up!", self.client.get(done["redirect"]).get_data(as_text=True))

    def test_abandon_and_ownership(self):
        register(self.client)
        gid = self.start("easy")
        self.api(f"/api/game/{gid}/abandon")
        self.assertEqual(self.client.get(f"/results/{gid}").status_code, 302)
        other = app.test_client()
        register(other, "second_user", "second@example.com")
        self.assertEqual(other.get(f"/results/{gid}").status_code, 404)

    # ---- achievements / leaderboard / settings ----
    def test_achievements_and_leaderboard(self):
        register(self.client)
        gid = self.start("easy")
        self.solve(gid, "easy")
        results = self.client.get(f"/results/{gid}").get_data(as_text=True)
        self.assertIn("Perfect Round", results)                # no hints used
        self.assertIn("1 of 6", self.client.get("/achievements").get_data(as_text=True).replace("1 of 6 milestone", "1 of 6"))
        board = self.client.get("/leaderboard?period=daily").get_data(as_text=True)
        self.assertIn("maya_lin", board)
        self.assertIn("(You)", board)

    def test_settings_save_and_validation(self):
        register(self.client)
        ok = self.api("/api/settings", {"full_name": "Maya L", "username": "maya_new",
                                        "email": "new@example.com", "theme": "dark",
                                        "sound_effects": False, "notify_daily": True, "notify_rank": True})
        self.assertEqual(ok.status_code, 200)
        self.assertIn('data-theme="dark"', self.client.get("/profile").get_data(as_text=True))
        bad = self.api("/api/settings", {"full_name": "M", "username": "x!", "email": "nope",
                                         "new_password": "short", "current_password": "wrong"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual({"full_name", "username", "email", "current_password", "new_password",
                          "confirm_password"} - set(bad.get_json()["errors"]), set())
        change = self.api("/api/settings", {"full_name": "Maya L", "username": "maya_new",
                                            "email": "new@example.com", "theme": "light",
                                            "current_password": "supersecret1",
                                            "new_password": "evenbetter22", "confirm_password": "evenbetter22"})
        self.assertEqual(change.status_code, 200)


if __name__ == "__main__":
    unittest.main()
