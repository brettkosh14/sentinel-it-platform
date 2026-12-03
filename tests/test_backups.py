import tempfile
import unittest
from pathlib import Path
from sentinel import create_app
from sentinel.auth import create_user
from tests.auth_helpers import login_as


class BackupWebTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = create_app({'TESTING': True, 'DATABASE': str(Path(tmp.name) / 'test.db')})
        self.client = self.app.test_client()
        with self.app.app_context():
            for role in ('admin', 'technician', 'analyst', 'employee'):
                create_user(role, 'test-password-123', role)

    def test_permissions(self):
        self.assertEqual(self.client.get('/backups').status_code, 302)
        for role in ('employee', 'technician', 'analyst'):
            client = self.app.test_client()
            self.assertEqual(login_as(client, role, 'test-password-123').status_code, 302)
            self.assertEqual(client.get('/backups').status_code, 403)
            self.assertEqual(client.post('/backups', data={'action':'create'}).status_code, 403)

    def test_admin_create_and_drill(self):
        self.assertEqual(login_as(self.client, 'admin', 'test-password-123').status_code, 302)
        self.assertEqual(self.client.get('/backups').status_code, 200)
        self.assertEqual(self.client.post('/backups', data={'action':'create'}).status_code, 403)
        with self.client.session_transaction() as s:
            token = s['csrf']
        response = self.client.post('/backups', data={'action':'create','csrf':token})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Created and verified', response.data)
        name = next((Path(self.app.config['DATABASE']).parent / 'backups').glob('*.db')).name
        response = self.client.post('/backups', data={'action':'drill','name':name,'csrf':token})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Recovery drill passed', response.data)
