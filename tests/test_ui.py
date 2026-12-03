import tempfile
import unittest
from pathlib import Path
from sentinel import create_app
from sentinel.auth import create_user
from tests.auth_helpers import login_as

class InterfaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = create_app({'TESTING':True,'DATABASE':str(Path(tmp.name)/'test.db')})
        with self.app.app_context():
            for role in ('admin','analyst','technician','employee'):
                create_user(role,'test-password-123',role)

    def client_for(self, role):
        client = self.app.test_client()
        self.assertEqual(login_as(client,role,'test-password-123').status_code,302)
        return client

    def test_admin_navigation(self):
        client = self.client_for('admin')
        for path in ('/','/monitoring','/health-center','/assets','/soc','/incidents','/remediation','/backups','/audit'):
            response = client.get(path)
            self.assertEqual(response.status_code,200,path)
            self.assertIn(b'id="module-nav"',response.data,path)
            self.assertIn(b'href="/audit"',response.data,path)

    def test_employee_navigation(self):
        client = self.client_for('employee')
        response = client.get('/')
        for path in ('/monitoring','/assets','/soc','/incidents','/audit','/backups','/remediation','/health-center'):
            self.assertNotIn(f'href="{path}"'.encode(),response.data)
            self.assertEqual(client.get(path).status_code,403,path)
        self.assertNotIn(b'id="overview-live"',response.data)

    def test_staff_navigation(self):
        for role in ('analyst','technician'):
            response = self.client_for(role).get('/')
            self.assertIn(b'href="/assets"',response.data)
            self.assertNotIn(b'href="/audit"',response.data)
            self.assertEqual(b'href="/soc"' in response.data,role=='analyst')

    def test_static_assets(self):
        with self.app.test_client() as client:
            for filename in ('sentinel11.css','sentinel11.js'):
                self.assertEqual(client.get('/static/'+filename).status_code,200)
            self.assertIn(b'Sign in',client.get('/login').data)

    def test_logout_from_shared_layout(self):
        client = self.client_for('admin')
        self.assertIn(b'action="/logout"',client.get('/assets').data)
        with client.session_transaction() as session: csrf=session['csrf']
        self.assertEqual(client.post('/logout',data={'csrf':csrf}).status_code,302)
        self.assertEqual(client.get('/assets').status_code,302)
