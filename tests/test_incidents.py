import tempfile
import unittest
from pathlib import Path
from sentinel import create_app
from sentinel.auth import create_user
from sentinel.database import get_db
from sentinel.soc import compare_snapshots
from tests.auth_helpers import login_as


class IncidentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app=create_app({'TESTING':True,'DATABASE':str(Path(self.temp.name)/'test.db')})
        self.client=self.app.test_client()
        with self.app.app_context():
            for role in ('admin','analyst','employee','technician'):
                create_user(role,'test-password-123',role)

    def login(self,role='analyst'):
        self.assertEqual(login_as(self.client,role,'test-password-123').status_code,302)

    def post(self,path,**data):
        with self.client.session_transaction() as s: data['csrf']=s['csrf']
        return self.client.post(path,data=data)

    def create(self):
        self.login()
        self.assertEqual(self.post('/incidents',title='Lab incident',severity='High').status_code,302)

    def test_anonymous(self):
        self.assertEqual(self.client.get('/incidents').status_code,302)
        self.assertEqual(self.client.post('/incidents').status_code,401)

    def test_employee_denied(self):
        self.login('employee')
        self.assertEqual(self.client.get('/incidents').status_code,403)
        self.assertEqual(self.post('/incidents',title='Forbidden',severity='High').status_code,403)

    def test_technician_denied(self):
        self.login('technician')
        self.assertEqual(self.client.get('/incidents/1/report').status_code,403)

    def test_create_and_view(self):
        self.create()
        self.assertIn(b'Lab incident',self.client.get('/incidents').data)
        self.assertIn(b'Manually registered investigation',self.client.get('/incidents/1').data)
        self.assertEqual(self.client.get('/incidents/999').status_code,404)

    def test_invalid_and_csrf(self):
        self.login()
        self.assertEqual(self.client.post('/incidents',data={'title':'No CSRF'}).status_code,403)
        self.assertEqual(self.post('/incidents',title='Invalid',severity='Unknown').status_code,400)

    def test_assign_and_note(self):
        self.create()
        with self.app.app_context():
            aid=get_db().execute("SELECT id FROM users WHERE username='analyst'").fetchone()[0]
            eid=get_db().execute("SELECT id FROM users WHERE username='employee'").fetchone()[0]
        self.assertEqual(self.post('/incidents/1/update',severity='Critical',assignee=str(eid)).status_code,400)
        self.assertEqual(self.post('/incidents/1/update',severity='Critical',assignee=str(aid)).status_code,302)
        self.assertEqual(self.post('/incidents/1/notes',note='Reviewed lab evidence').status_code,302)
        with self.app.app_context():
            row=get_db().execute('SELECT * FROM incidents WHERE id=1').fetchone()
            self.assertEqual((row['severity'],row['assignee_id']),('Critical',aid))
            self.assertEqual(get_db().execute('SELECT COUNT(*) FROM incident_timeline').fetchone()[0],4)

    def test_lifecycle(self):
        self.create()
        self.assertEqual(self.post('/incidents/1/transition',status='Closed',reason='Skip').status_code,409)
        self.assertEqual(self.post('/incidents/1/transition',status='Investigating',reason='').status_code,400)
        for state in ('Investigating','Contained','Recovered','Closed'):
            self.assertEqual(self.post('/incidents/1/transition',status=state,reason='Lab validation').status_code,302)
        self.assertEqual(self.post('/incidents/1/notes',note='Closed case').status_code,409)
        self.assertEqual(self.post('/incidents/1/transition',status='Investigating',reason='New evidence').status_code,302)
        with self.app.app_context():
            self.assertEqual(get_db().execute('SELECT status FROM incidents').fetchone()[0],'Investigating')

    def test_soc_evidence_and_report(self):
        self.login()
        with self.app.app_context():
            db=get_db()
            compare_snapshots(db,'files',{'demo.txt':'a'})
            compare_snapshots(db,'files',{'demo.txt':'b'})
            db.commit()
        self.assertEqual(self.post('/soc/1/escalate').status_code,302)
        self.assertIn(b'FILE_CHANGED',self.client.get('/incidents/1').data)
        report=self.client.get('/incidents/1/report')
        self.assertEqual(report.status_code,200)
        self.assertIn('attachment',report.headers['Content-Disposition'])
        self.assertIn(b'Previous SHA-256',report.data)
