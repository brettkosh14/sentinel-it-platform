from tests.auth_helpers import login_test_admin
import tempfile
import unittest
from pathlib import Path

from sentinel import create_app


class SentinelTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(Path(self.temp.name) / "test.db")
        })
        self.client = self.app.test_client()
        login_test_admin(self.app, self.client)
        self.client.get("/")

        with self.client.session_transaction() as session:
            self.csrf = session["csrf"]

    def tearDown(self):
        self.temp.cleanup()

    def test_dashboard(self):
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.json["status"], "operational")

    def test_create_ticket(self):
        response = self.client.post("/tickets", data={
            "title": "DNS failure",
            "priority": "High",
            "csrf": self.csrf
        }, follow_redirects=True)

        self.assertIn(b"DNS failure", response.data)

    def test_invalid_ticket(self):
        response = self.client.post("/tickets", data={
            "title": "",
            "priority": "High",
            "csrf": self.csrf
        })

        self.assertEqual(response.status_code, 400)

    def test_csrf_protection(self):
        response = self.client.post("/tickets", data={
            "title": "Test ticket",
            "priority": "High"
        })

        self.assertEqual(response.status_code, 403)

    def test_resolve_ticket(self):
        self.client.post("/tickets", data={
            "title": "Network failure",
            "priority": "High",
            "csrf": self.csrf
        })

        response = self.client.post("/tickets/1/status", data={
            "status": "Resolved",
            "csrf": self.csrf
        }, follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertRegex(response.data, rb'<option\s+selected>\s*Resolved\s*</option>')


if __name__ == "__main__":
    unittest.main()
