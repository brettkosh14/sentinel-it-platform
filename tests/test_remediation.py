import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from tests.auth_helpers import login_as
from sentinel.remediation_core import execute


class RemediationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = create_app({'TESTING': True, 'DATABASE': str(Path(temp.name)/'test.db')})
        self.client = self.app.test_client()
        with self.app.app_context():
            for role in ('admin','technician','analyst','employee'):
                create_user(role,'test-password-123',role)

    def login(self, role):
        self.assertEqual(login_as(self.client,role,'test-password-123').status_code,302)

    def post(self, path, **data):
        with self.client.session_transaction() as s:
            data['csrf'] = s['csrf']
        return self.client.post(path,data=data)

    def submit(self):
        self.assertEqual(self.post('/remediation/request',action='restart_lab',reason='Lab failure').status_code,302)

    def test_unauthenticated(self):
        self.assertEqual(self.client.get('/remediation').status_code,302)
        self.assertEqual(self.client.post('/remediation/request').status_code,401)

    def test_employee(self):
        self.login('employee')
        self.assertEqual(self.client.get('/remediation').status_code,403)

    def test_technician(self):
        self.login('technician')
        self.submit()
        self.assertIn(b'Lab failure', self.client.get('/remediation').data)
        self.assertEqual(self.post('/remediation/1/execute',confirm='yes').status_code,403)

    def test_analyst(self):
        self.login('analyst')
        self.assertEqual(self.client.get('/remediation').status_code,200)
        self.assertEqual(self.post('/remediation/request',action='dns_check',reason='test').status_code,403)

    def test_invalid_and_csrf(self):
        self.login('admin')
        self.assertEqual(self.client.post('/remediation/request',data={'action':'dns_check'}).status_code,403)
        self.assertEqual(self.post('/remediation/request',action='arbitrary_shell',reason='test').status_code,400)
        self.submit()
        self.assertEqual(self.post('/remediation/1/execute').status_code,400)

    @patch('sentinel.remediation.execute',return_value=(True,'Verified'))
    def test_approval_and_duplicate(self, runner):
        self.login('admin')
        self.submit()
        runner.assert_not_called()
        self.assertEqual(self.post('/remediation/1/execute',confirm='yes').status_code,302)
        self.assertEqual(self.post('/remediation/1/execute',confirm='yes').status_code,409)
        runner.assert_called_once_with('restart_lab')
        with self.app.app_context():
            job = get_db().execute('SELECT * FROM remediation_jobs').fetchone()
            self.assertEqual((job['status'],job['decided_by'],job['result']),('Succeeded','admin','Verified'))

    @patch('sentinel.remediation.execute',return_value=(False,'Verification failed'))
    def test_failure(self, runner):
        self.login('admin')
        self.submit()
        self.assertEqual(self.post('/remediation/1/execute',confirm='yes').status_code,302)
        with self.app.app_context():
            self.assertEqual(get_db().execute('SELECT status FROM remediation_jobs').fetchone()[0],'Failed')

    @patch('sentinel.remediation.execute')
    def test_rejection(self, runner):
        self.login('admin')
        self.submit()
        self.assertEqual(self.post('/remediation/1/reject').status_code,302)
        self.assertEqual(self.post('/remediation/1/execute',confirm='yes').status_code,409)
        runner.assert_not_called()

    @patch('sentinel.remediation_core.probe',side_effect=[False,True])
    @patch('sentinel.remediation_core.command',return_value=(0,''))
    def test_fixed_restart(self, cmd, probe):
        self.assertTrue(execute('restart_lab')[0])
        cmd.assert_called_once_with(['systemctl','--user','restart','sentinel-lab-demo.service'])

    @patch('sentinel.remediation_core.command')
    def test_unknown_action(self, cmd):
        with self.assertRaises(ValueError):
            execute('invalid')
        cmd.assert_not_called()
