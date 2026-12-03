import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from sentinel.soc import compare_snapshots, file_snapshot, scan_security
from tests.auth_helpers import login_as


class SOCTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app({'TESTING':True,'DATABASE':str(Path(self.temp.name)/'test.db')})
        self.client = self.app.test_client()

    def login(self,role):
        with self.app.app_context():
            create_user(role,'test-password-123',role)
        self.assertEqual(login_as(self.client,role,'test-password-123').status_code,302)

    def post(self,path):
        with self.client.session_transaction() as s: token=s['csrf']
        return self.client.post(path,data={'csrf':token})

    def seed(self):
        with self.app.app_context():
            db=get_db()
            compare_snapshots(db,'files',{'test.txt':'a'})
            compare_snapshots(db,'files',{'test.txt':'b'})
            db.commit()

    def test_anonymous(self):
        self.assertEqual(self.client.get('/soc').status_code,302)
        self.assertEqual(self.client.post('/soc/scan').status_code,401)

    def test_employee_denied(self):
        self.login('employee')
        self.assertEqual(self.client.get('/soc').status_code,403)
        self.assertEqual(self.post('/soc/scan').status_code,403)

    def test_technician_denied(self):
        self.login('technician')
        self.assertEqual(self.client.get('/soc').status_code,403)

    def test_analyst_dashboard_and_csrf(self):
        self.login('analyst')
        self.assertEqual(self.client.get('/soc').status_code,200)
        self.assertEqual(self.client.post('/soc/scan').status_code,403)

    def test_file_hash_and_symlink(self):
        folder=Path(self.temp.name)/'watch'; folder.mkdir()
        path=folder/'test.txt'; path.write_text('initial')
        (folder/'link').symlink_to(path)
        first=file_snapshot(folder)
        self.assertEqual(set(first),{'test.txt'})
        path.write_text('changed')
        self.assertNotEqual(first,file_snapshot(folder))

    def test_baseline_dedup_and_removal(self):
        with self.app.app_context():
            db=get_db()
            self.assertEqual(compare_snapshots(db,'files',{'a':'x'}),0)
            self.assertEqual(compare_snapshots(db,'files',{'a':'y','b':'z'}),2)
            self.assertEqual(compare_snapshots(db,'files',{'a':'y','b':'z'}),0)
            self.assertEqual(compare_snapshots(db,'files',{'a':'y'}),1)
            self.assertEqual(db.execute('SELECT count(*) FROM soc_events').fetchone()[0],3)

    def test_new_local_listener(self):
        with self.app.app_context():
            db=get_db()
            compare_snapshots(db,'ports',{})
            self.assertEqual(compare_snapshots(db,'ports',{'127.0.0.1:8765':'LISTEN'}),1)
            self.assertEqual(compare_snapshots(db,'ports',{'127.0.0.1:8765':'LISTEN'}),0)

    def test_login_threshold_and_unavailable(self):
        with self.app.app_context(), patch('sentinel.soc.file_snapshot',return_value={'a':'x'}), patch('sentinel.soc.port_snapshot',return_value={}):
            db=get_db(); db.execute('INSERT INTO login_failures VALUES (?,?,?)',('lab-user',5,int(time.time())+300)); db.commit()
            self.assertEqual(scan_security(),1)
            self.assertEqual(scan_security(),0)
            with patch('sentinel.soc.file_snapshot',side_effect=OSError('denied')):
                self.assertEqual(scan_security(),0)
            row=db.execute("SELECT * FROM soc_observations WHERE source='files'").fetchone()
            self.assertEqual(row['state'],'Unavailable')
            self.assertIn('"a"',row['snapshot'])

    def test_acknowledge_and_escalate(self):
        self.login('analyst'); self.seed()
        self.assertEqual(self.post('/soc/1/acknowledge').status_code,302)
        self.assertEqual(self.post('/soc/1/escalate').status_code,302)
        self.assertEqual(self.post('/soc/1/escalate').status_code,409)
        with self.app.app_context():
            db=get_db(); row=db.execute('SELECT * FROM soc_events').fetchone()
            self.assertEqual(row['status'],'Escalated')
            self.assertEqual(db.execute('SELECT count(*) FROM incidents').fetchone()[0],1)
