"""Small, structured audit store. No request bodies, secrets or raw URLs."""
import sqlite3

SCHEMA = '''CREATE TABLE IF NOT EXISTS audit_events (
 id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 actor TEXT NOT NULL, role TEXT NOT NULL, action TEXT NOT NULL,
 target TEXT NOT NULL, http_status INTEGER, outcome TEXT NOT NULL
)'''


def initialize(database):
    with sqlite3.connect(database) as db:
        db.execute(SCHEMA)
        db.execute('CREATE INDEX IF NOT EXISTS audit_action_idx ON audit_events(action,id)')


def record(database, actor, role, action, target='', status=None, outcome='recorded'):
    with sqlite3.connect(database, timeout=1) as db:
        db.execute('INSERT INTO audit_events(actor,role,action,target,http_status,outcome) VALUES (?,?,?,?,?,?)',
                   (actor, role, action, target, status, outcome))


def outcome_for(status):
    if status in (401,403,429): return 'Denied'
    if status >= 400: return 'Error'
    if status >= 300: return 'Redirected'
    return 'HTTP success'


def search(db, action='', actor='', outcome='', limit=100, before=None):
    clauses=[]; args=[]
    for column, value in [('action',action),('actor',actor),('outcome',outcome)]:
        if value:
            clauses.append(column+' = ?'); args.append(value)
    if before is not None:
        clauses.append('id < ?'); args.append(before)
    query='SELECT * FROM audit_events'
    if clauses: query += ' WHERE ' + ' AND '.join(clauses)
    return db.execute(query+' ORDER BY id DESC LIMIT ?', (*args, min(500,max(1,limit)))).fetchall()
