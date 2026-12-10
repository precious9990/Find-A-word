import os
import re
import sqlite3
import tempfile
import unittest

_tmp = tempfile.mkdtemp()
os.environ["FINDAWORD_DB"] = os.path.join(_tmp, "test.db")
os.environ["SECRET_KEY"] = "test-secret"

from app import app, make_reset_token  # noqa: E402

app.config["TESTING"] = True
PAGES = ["/", "/how-to-play", "/contact", "/login", "/register", "/forgot-password"]


def csrf(client, path="/how-to-play"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def signup(client, username="maya_lin", email="maya@example.com", password="supersecret1", confirm=None):
    return client.post("/register", data={
        "csrf_token": csrf(client, "/register"), "full_name": "Maya Lin", "username": username,
        "email": email, "password": password, "confirm": confirm or password})


class Tests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with sqlite3.connect(app.config["DATABASE"]) as db:
            for table in ("games", "contact_messages", "users"):
                db.execute(f"DELETE FROM {table}")

    def test_public_pages_load(self):
        for p in PAGES:
            self.assertEqual(self.client.get(p).status_code, 200, p)
        self.assertEqual(self.client.get("/nope").status_code, 404)

    def test_dashboard_requires_login(self):
        r = self.client.get("/dashboard")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login?next=/dashboard", r.headers["Location"])

    def test_register_validation(self):
        self.assertIn("do not match", signup(self.client, confirm="different1").get_data(as_text=True))
        self.assertIn("Minimum 8", signup(self.client, password="short").get_data(as_text=True))
        self.assertEqual(signup(self.client).status_code, 302)
        self.client.post("/logout", data={"csrf_token": csrf(self.client)})
        self.assertIn("taken", signup(self.client, email="other@example.com").get_data(as_text=True))

    def test_register_login_logout(self):
        self.assertEqual(signup(self.client).status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
        self.client.post("/logout", data={"csrf_token": csrf(self.client)})
        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        bad = self.client.post("/login", data={"csrf_token": csrf(self.client), "identifier": "maya_lin", "password": "wrongpass1"})
        self.assertIn("Invalid email/username or password", bad.get_data(as_text=True))
        ok = self.client.post("/login", data={"csrf_token": csrf(self.client), "identifier": "MAYA@example.com", "password": "supersecret1"})
        self.assertEqual(ok.status_code, 302)

    def test_open_redirect_blocked(self):
        signup(self.client)
        self.client.post("/logout", data={"csrf_token": csrf(self.client)})
        r = self.client.post("/login?next=//evil.com", data={"csrf_token": csrf(self.client), "identifier": "maya_lin", "password": "supersecret1"})
        self.assertTrue(r.headers["Location"].endswith("/dashboard"))

    def test_csrf_required(self):
        self.assertEqual(self.client.post("/login", data={"identifier": "a", "password": "b"}).status_code, 400)

    def test_contact_saves_message(self):
        data = {"csrf_token": csrf(self.client, "/contact"), "name": "Jordan", "email": "j@school.edu",
                "subject": "Help", "message": "I need some help please"}
        self.assertEqual(self.client.post("/contact", data=data).status_code, 302)
        with sqlite3.connect(app.config["DATABASE"]) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0], 1)
        data["message"] = "short"
        self.assertIn("at least 10", self.client.post("/contact", data=data).get_data(as_text=True))

    def test_password_reset_flow(self):
        signup(self.client)
        self.client.post("/logout", data={"csrf_token": csrf(self.client)})
        with app.app_context(), app.test_request_context():
            from db import get_db
            token = make_reset_token(get_db().execute("SELECT * FROM users").fetchone())
        self.assertEqual(self.client.get(f"/reset-password/{token}").status_code, 200)
        r = self.client.post(f"/reset-password/{token}", data={"csrf_token": csrf(self.client, f"/reset-password/{token}"), "password": "brandnew123", "confirm": "brandnew123"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get(f"/reset-password/{token}").status_code, 400)   # single use
        self.assertEqual(self.client.get("/reset-password/garbage").status_code, 400)
        ok = self.client.post("/login", data={"csrf_token": csrf(self.client), "identifier": "maya_lin", "password": "brandnew123"})
        self.assertEqual(ok.status_code, 302)

    def test_dashboard_shows_real_stats(self):
        signup(self.client)
        with sqlite3.connect(app.config["DATABASE"]) as db:
            uid = db.execute("SELECT id FROM users").fetchone()[0]
            for score in (400, 950):
                db.execute("""INSERT INTO games (user_id, difficulty, grid, status, words_total, words_found, score,
                              time_taken, started_at, finished_at) VALUES (?, 'hard', 'A', 'completed', 6, 6, ?, 140, 0, datetime('now'))""", (uid, score))
        html = self.client.get("/dashboard").get_data(as_text=True)
        for expected in ("Welcome back, Maya!", "1,350", "950", "#1 Global", "Hard Level"):
            self.assertIn(expected, html)


if __name__ == "__main__":
    unittest.main()
