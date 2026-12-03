import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from sentinel.backup_core import BackupStore


class BackupCoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name) / 'live.db'
        with closing(sqlite3.connect(self.database)) as db:
            for table in ('users', 'tickets', 'assets', 'incidents'):
                db.execute(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY)')
            db.execute('INSERT INTO tickets VALUES (1)')
            db.commit()
        self.store = BackupStore(self.database, Path(tmp.name) / 'backups')

    def test_create_verify(self):
        name = self.store.create()
        self.assertEqual(self.store.verify(name)['counts']['tickets'], 1)
        self.assertEqual(len(self.store.list()), 1)
        self.assertEqual((self.store.directory / name).stat().st_mode & 0o777, 0o600)

    def test_recovery_drill_preserves_live(self):
        name = self.store.create()
        with closing(sqlite3.connect(self.database)) as db:
            db.execute('INSERT INTO tickets VALUES (2)')
            db.commit()
        self.assertEqual(self.store.drill(name)['tickets'], 1)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM tickets').fetchone()[0], 2)

    def test_tampering(self):
        name = self.store.create()
        with (self.store.directory / name).open('ab') as stream:
            stream.write(b'changed')
        with self.assertRaises(ValueError):
            self.store.verify(name)
        with self.assertRaises(ValueError):
            self.store.drill(name)

    def test_retention(self):
        first = self.store.create(1)
        second = self.store.create(1)
        self.assertNotEqual(first, second)
        self.assertEqual([r['name'] for r in self.store.list()], [second])

    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            self.store.verify('../live.db')

    def test_wal_snapshot(self):
        with closing(sqlite3.connect(self.database)) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('INSERT INTO tickets VALUES (2)')
            db.commit()
            name = self.store.create()
            self.assertEqual(self.store.verify(name)['counts']['tickets'], 2)

    def test_failed_snapshot_preserves_existing(self):
        name = self.store.create()
        with closing(sqlite3.connect(self.database)) as db:
            db.execute('DROP TABLE users')
            db.commit()
        with self.assertRaises(ValueError):
            self.store.create(1)
        self.assertEqual(self.store.verify(name)['counts']['tickets'], 1)
