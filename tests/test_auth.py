import tempfile
import unittest
from pathlib import Path
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from tests.auth_helpers import login_as


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app({'TESTING': True, 'DATABASE': str(Path(self.temp.name)/'auth.db')})
        self.client = self.app.test_client()
        self.password = 'test-password-123'

    def user(self, role, username=None):
        username = username or role
        with self.app.app_context():
            create_user(username, self.password, role)
        return username

    def sign_in(self, role, username=None):
        name = self.user(role, username)
        self.assertEqual(login_as(self.client, name, self.password).status_code, 302)

    def csrf(self):
        with self.client.session_transaction() as s:
            return s['csrf']

    def test_anonymous(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.assertEqual(self.client.get('/api/metrics').status_code, 401)
        self.assertEqual(self.client.post('/tickets').status_code, 401)

    def test_hash_and_login(self):
        self.sign_in('admin')
        with self.app.app_context():
            row = get_db().execute('SELECT password_hash FROM users').fetchone()
            self.assertNotEqual(row['password_hash'], self.password)
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_wrong_password(self):
        self.user('admin')
        self.assertEqual(login_as(self.client, 'admin', 'wrong').status_code, 401)

    def test_throttle(self):
        self.user('admin')
        for _ in range(5):
            self.assertEqual(login_as(self.client, 'admin', 'wrong').status_code, 401)
        self.assertEqual(login_as(self.client, 'admin', self.password).status_code, 429)

    def test_login_csrf(self):
        self.user('admin')
        self.assertEqual(self.client.post('/login', data={'username':'admin','password':self.password}).status_code,403)

    def test_employee_permissions(self):
        self.sign_in('employee')
        for path in ('/monitoring', '/api/metrics', '/health-center'):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post('/tickets/1/status', data={'csrf':self.csrf(),'status':'Resolved'}).status_code,403)
        self.assertEqual(self.client.post('/tickets',data={'csrf':self.csrf(),'title':'Own issue','priority':'Low'}).status_code,302)
        self.assertIn(b'Own issue', self.client.get('/').data)

    def test_employee_ticket_isolation(self):
        self.sign_in('employee', 'first-user')
        self.client.post('/tickets',data={'csrf':self.csrf(),'title':'Private issue','priority':'High'})
        self.client.post('/logout',data={'csrf':self.csrf()})
        self.sign_in('employee', 'second-user')
        self.assertNotIn(b'Private issue', self.client.get('/').data)
        self.client.post('/logout',data={'csrf':self.csrf()})
        self.sign_in('technician')
        self.assertIn(b'Private issue', self.client.get('/').data)

    def test_staff_permissions(self):
        for role in ('technician','analyst','admin'):
            self.sign_in(role)
            self.assertEqual(self.client.get('/monitoring').status_code,200)
            self.assertEqual(self.client.get('/health-center').status_code,200)
            self.client.post('/logout',data={'csrf':self.csrf()})

    def test_logout(self):
        self.sign_in('admin')
        self.assertEqual(self.client.post('/logout').status_code,403)
        self.assertEqual(self.client.post('/logout',data={'csrf':self.csrf()}).status_code,302)
        self.assertEqual(self.client.get('/').status_code,302)
