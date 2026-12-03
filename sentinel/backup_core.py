"""Private SQLite snapshots and non-destructive recovery checks (Linux)."""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import fcntl

NAME = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{12}\.db')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def connect_readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)


def check_database(path):
    with closing(connect_readonly(path)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity check failed.')
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'users', 'tickets', 'assets', 'incidents'}.issubset(tables):
            raise ValueError('Required SENTINEL tables missing.')
        return {name: db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
                for name in ('users', 'tickets', 'assets', 'incidents')}


class BackupStore:
    def __init__(self, database, directory):
        self.database = Path(database).resolve()
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.directory.is_symlink() or not self.directory.is_dir():
            raise ValueError('Invalid backup directory.')
        self.directory.chmod(0o700)

    @contextmanager
    def locked(self):
        fd = os.open(self.directory / '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def paths(self, name):
        if not NAME.fullmatch(name):
            raise ValueError('Invalid backup identifier.')
        path = self.directory / name
        manifest = path.with_suffix('.json')
        if path.is_symlink() or manifest.is_symlink():
            raise ValueError('Symbolic links are not supported.')
        return path, manifest

    def list(self):
        results = []
        for path in sorted(self.directory.glob('*.db'), key=lambda p: (p.lstat().st_mtime_ns, p.name), reverse=True):
            if NAME.fullmatch(path.name) and path.is_file() and not path.is_symlink():
                results.append({'name': path.name, 'size': path.stat().st_size})
        return results

    def _verify(self, name):
        path, manifest = self.paths(name)
        data = json.loads(manifest.read_text())
        if not isinstance(data, dict) or data.get('name') != name or data.get('sha256') != digest(path):
            raise ValueError('Backup checksum mismatch.')
        return {'sha256': data['sha256'], 'counts': check_database(path)}

    def verify(self, name):
        with self.locked():
            return self._verify(name)

    def create(self, keep=10):
        if not 1 <= keep <= 100:
            raise ValueError('Retention must be between 1 and 100.')
        with self.locked():
            name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:12] + '.db'
            path, manifest = self.paths(name)
            with tempfile.TemporaryDirectory(dir=self.directory) as work:
                temp = Path(work) / 'snapshot.db'
                with closing(connect_readonly(self.database)) as src, closing(sqlite3.connect(temp)) as dst:
                    src.backup(dst)
                temp.chmod(0o600)
                check_database(temp)
                info = {'name': name, 'sha256': digest(temp)}
                meta = Path(work) / 'manifest.json'
                meta.write_text(json.dumps(info, indent=2) + '\n')
                meta.chmod(0o600)
                os.replace(temp, path)
                os.replace(meta, manifest)
            self._verify(name)
            # Retain newest verified snapshots, preserving the just-created one.
            candidates = [r['name'] for r in self.list() if r['name'] != name]
            for old in candidates[keep-1:]:
                # Preserve damaged snapshots for investigation; never prune them silently.
                try:
                    self._verify(old)
                except (ValueError, OSError, sqlite3.Error):
                    continue
                old_path, old_meta = self.paths(old)
                old_path.unlink()
                old_meta.unlink()
            return name

    def drill(self, name):
        with self.locked():
            verified = self._verify(name)
            path, _ = self.paths(name)
            with tempfile.TemporaryDirectory(dir=self.directory) as work:
                restored = Path(work) / 'recovered.db'
                with closing(connect_readonly(path)) as src, closing(sqlite3.connect(restored)) as dst:
                    src.backup(dst)
                counts = check_database(restored)
                if counts != verified['counts']:
                    raise ValueError('Recovery record counts differ.')
            return counts
