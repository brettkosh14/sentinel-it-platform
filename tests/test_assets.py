import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from tests.auth_helpers import login_as


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app({'TESTING': True, 'DATABASE': str(Path(self.temp.name)/'test.db')})
        self.client = self.app.test_client()

    def login(self, role='admin'):
        with self.app.app_context():
            create_user(role, 'test-password-123', role)
        self.assertEqual(login_as(self.client, role, 'test-password-123').status_code, 302)

    def post(self, path, **fields):
        with self.client.session_transaction() as s:
            fields['csrf'] = s['csrf']
        return self.client.post(path, data=fields)

    def asset(self):
        self.assertEqual(self.post('/assets', hostname='lab-server', asset_type='Server', status='Active').status_code, 302)
        return 1

    def test_anonymous(self):
        self.assertEqual(self.client.get('/assets').status_code, 302)
        self.assertEqual(self.client.post('/assets/local').status_code, 401)

    def test_employee_denied(self):
        self.login('employee')
        self.assertEqual(self.client.get('/assets').status_code, 403)
        self.assertEqual(self.post('/assets/local').status_code, 403)
        self.assertEqual(self.client.get('/assets/1').status_code, 403)

    def test_analyst_read_only(self):
        self.login('analyst')
        self.assertEqual(self.client.get('/assets').status_code, 200)
        self.assertEqual(self.post('/assets/local').status_code, 403)
        self.assertEqual(self.post('/assets/1/edit').status_code, 403)

    def test_register_and_edit(self):
        self.login('technician')
        self.asset()
        self.assertIn(b'lab-server', self.client.get('/assets').data)
        self.assertEqual(self.post('/assets/1/edit', hostname='lab-server', asset_type='Server', status='Maintenance', owner='Lab team').status_code,302)
        self.assertIn(b'Lab team', self.client.get('/assets/1').data)

    def test_invalid_and_csrf(self):
        self.login()
        self.assertEqual(self.post('/assets', hostname='', asset_type='Server', status='Active').status_code,400)
        self.assertEqual(self.client.post('/assets/local').status_code,403)
        self.assertEqual(self.client.get('/assets/999').status_code,404)

    def test_local_import_idempotent(self):
        self.login()
        with patch('sentinel.assets.local_inventory',return_value=('test-host','Linux','CPU',4,64)):
            for _ in range(2): self.assertEqual(self.post('/assets/local').status_code,302)
        with self.app.app_context():
            self.assertEqual(get_db().execute('SELECT count(*) FROM assets').fetchone()[0],1)
        self.assertIn(b'test-host', self.client.get('/assets/1').data)

    def test_maintenance(self):
        self.login()
        self.asset()
        self.assertEqual(self.post('/assets/1/maintenance', note='Verified backup').status_code,302)
        self.assertIn(b'Verified backup',self.client.get('/assets/1').data)

    def test_ticket_link_unlink(self):
        self.login()
        self.asset()
        self.assertEqual(self.post('/tickets', title='Lab DNS problem', priority='High').status_code,302)
        self.assertEqual(self.post('/assets/1/link',ticket_id=1).status_code,302)
        self.assertEqual(self.post('/assets/1/link',ticket_id=1).status_code,409)
        self.assertIn(b'Lab DNS problem',self.client.get('/assets/1').data)
        self.assertEqual(self.post('/assets/1/unlink/1').status_code,302)
        with self.app.app_context():
            self.assertIsNone(get_db().execute('SELECT asset_id FROM tickets WHERE id=1').fetchone()[0])

    def test_software_refresh(self):
        self.login()
        with patch('sentinel.assets.local_inventory',return_value=('test-host','Linux','CPU',4,64)):
            self.post('/assets/local')
        with patch('sentinel.assets.installed_packages',return_value=[('demo-package','1.0')]):
            self.assertEqual(self.post('/assets/1/software').status_code,302)
        self.assertIn(b'demo-package',self.client.get('/assets/1?q=demo').data)
        with patch('sentinel.assets.installed_packages',side_effect=OSError('Unavailable')):
            self.assertEqual(self.post('/assets/1/software').status_code,503)
        self.assertIn(b'demo-package',self.client.get('/assets/1').data)
