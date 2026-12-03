import tempfile
import sqlite3
import unittest
from pathlib import Path
from sentinel.audit_core import initialize, record, search, outcome_for

class AuditCoreTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'test.db'; initialize(self.path)
        self.db=sqlite3.connect(self.path); self.db.row_factory=sqlite3.Row; self.addCleanup(self.db.close)
    def test_persistence_and_order(self):
        for n in range(3): record(self.path,'admin','admin','ticket.create',str(n),302,'Redirected')
        self.assertEqual([r['target'] for r in search(self.db)],['2','1','0'])
        initialize(self.path)
        self.assertEqual(len(search(self.db)),3)
    def test_filters_and_pagination(self):
        record(self.path,'admin','admin','ticket.create',status=302,outcome='Redirected')
        record(self.path,'anonymous','anonymous','auth.login',status=401,outcome='Denied')
        self.assertEqual(len(search(self.db,action='auth.login',actor='anonymous',outcome='Denied')),1)
        self.assertEqual(len(search(self.db,before=2)),1)
        self.assertEqual(len(search(self.db,actor="' OR 1=1 --")),0)
    def test_outcome(self):
        self.assertEqual([outcome_for(n) for n in [200,302,403,500]],['HTTP success','Redirected','Denied','Error'])
