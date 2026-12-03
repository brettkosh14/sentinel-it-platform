from tests.auth_helpers import login_test_admin
import tempfile
import unittest
from pathlib import Path

from sentinel import create_app
from sentinel.monitoring import collect_metrics


class MonitoringTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(
                Path(self.temp.name) / "test.db"
            )
        })

        self.client = self.app.test_client()
        login_test_admin(self.app, self.client)

    def tearDown(self):
        self.temp.cleanup()

    def test_monitoring_dashboard(self):
        response = self.client.get("/monitoring")
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b"Live Infrastructure", response.data
        )

    def test_metrics_endpoint(self):
        response = self.client.get("/api/metrics")

        self.assertEqual(response.status_code, 200)
        self.assertIn("cpu", response.json)
        self.assertIn("memory", response.json)
        self.assertIn("disk", response.json)
        self.assertIn("network", response.json)

    def test_metric_ranges(self):
        metrics = collect_metrics()

        for category in ("cpu", "memory", "disk"):
            percent = metrics[category]["percent"]

            self.assertGreaterEqual(percent, 0)
            self.assertLessEqual(percent, 100)

    def test_process_inventory(self):
        metrics = collect_metrics()

        self.assertLessEqual(
            len(metrics["processes"]), 10
        )

        self.assertGreaterEqual(
            metrics["process_count"], 0
        )

    def test_uptime(self):
        metrics = collect_metrics()
        self.assertGreaterEqual(metrics["uptime"], 0)


if __name__ == "__main__":
    unittest.main()
