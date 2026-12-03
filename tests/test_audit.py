import tempfile
import unittest
from pathlib import Path
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from tests.auth_helpers import login_as

class AuditWebTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.app=create_app({'TESTING':True,'DATABASE':str(Path(tmp.name)/'test.db')})
        self.client=self.app.test_client()
        with self.app.app_context():
            for role in ('admin','employee','analyst','technician'): create_user(role,'test-password-123',role)
    def rows(self):
        with self.app.app_context(): return get_db().execute('SELECT * FROM audit_events ORDER BY id').fetchall()
    def csrf(self):
        with self.client.session_transaction() as s: return s['csrf']
    def test_permissions(self):
        self.assertEqual(self.client.get('/audit').status_code,302)
        for role in ('employee','analyst','technician'):
            c=self.app.test_client(); login_as(c,role,'test-password-123')
            self.assertEqual(c.get('/audit').status_code,403)
        login_as(self.client,'admin','test-password-123')
        self.assertEqual(self.client.get('/audit').status_code,200)
    def test_login_and_logout(self):
        login_as(self.client,'admin','test-password-123')
        self.client.post('/logout',data={'csrf':self.csrf()})
        rows=self.rows()
        self.assertEqual([(r['actor'],r['outcome']) for r in rows[-2:]],[('admin','Authenticated'),('admin','Signed out')])
    def test_no_secrets(self):
        login_as(self.client,'admin','secret-wrong-password')
        rows=self.rows(); self.assertEqual(rows[-1]['outcome'],'Denied')
        text=str([tuple(r) for r in rows]); self.assertNotIn('secret-wrong-password',text); self.assertNotIn(self.csrf(),text)
    def test_ticket_and_target(self):
        login_as(self.client,'admin','test-password-123')
        self.client.post('/tickets',data={'title':'Private ticket contents','priority':'High','csrf':self.csrf()})
        self.client.post('/tickets/1/status',data={'status':'Resolved','csrf':self.csrf()})
        rows=self.rows(); self.assertEqual(rows[-1]['action'],'ticket.status'); self.assertEqual(rows[-1]['target'],'ticket_id=1')
        self.assertNotIn('Private ticket contents',str([tuple(r) for r in rows]))
    def test_csrf_denied(self):
        login_as(self.client,'admin','test-password-123')
        self.assertEqual(self.client.post('/tickets',data={'title':'Test'}).status_code,403)
        self.assertEqual(self.rows()[-1]['outcome'],'Denied')
    def test_filters(self):
        login_as(self.client,'admin','test-password-123')
        self.assertIn(b'Authenticated',self.client.get('/audit?action=auth.login&actor=admin').data)
