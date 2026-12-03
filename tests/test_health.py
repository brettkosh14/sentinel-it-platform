from tests.auth_helpers import login_test_admin
import tempfile
import unittest
from pathlib import Path

from sentinel import create_app
from sentinel.database import get_db
from sentinel.health import record_checks


class HealthTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(
                Path(self.temp.name) / "test.db"
            )
        })

        self.failure = {
            "rule": "test_service",
            "name": "Test service",
            "value": "Unavailable",
            "state": "Failed",
            "priority": "High"
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_automatic_ticket(self):
        with self.app.app_context():
            self.assertEqual(
                record_checks([self.failure]), 1
            )

            count = get_db().execute(
                "SELECT COUNT(*) FROM tickets"
            ).fetchone()[0]

            self.assertEqual(count, 1)

    def test_duplicate_prevention(self):
        with self.app.app_context():
            record_checks([self.failure])

            self.assertEqual(
                record_checks([self.failure]), 0
            )

    def test_recovery(self):
        with self.app.app_context():
            record_checks([self.failure])

            recovered = dict(
                self.failure,
                state="Healthy",
                value="Available"
            )

            record_checks([recovered])

            alert = get_db().execute(
                "SELECT status FROM alerts"
            ).fetchone()

            self.assertEqual(
                alert["status"], "Recovered"
            )

    def test_recurring_failure(self):
        with self.app.app_context():
            record_checks([self.failure])

            record_checks([
                dict(self.failure, state="Healthy")
            ])

            self.assertEqual(
                record_checks([self.failure]), 1
            )

    def test_unknown_state(self):
        with self.app.app_context():
            self.assertEqual(
                record_checks([
                    dict(self.failure, state="Unknown")
                ]), 0
            )

    def test_health_dashboard(self):
        client = self.app.test_client()
        login_test_admin(self.app, client)

        self.assertEqual(
            client.get("/health-center").status_code,
            200
        )


if __name__ == "__main__":
    unittest.main()
