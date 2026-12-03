"""Local security observation and alert triage, with no network probes."""
import hashlib
import json
import os
import stat
import time
from pathlib import Path

import click
import psutil
from flask import Blueprint, abort, current_app, g, redirect, render_template, request, session, url_for
from .database import get_db
from .auth import verify_csrf

soc = Blueprint('soc', __name__, cli_group='soc')


def init_soc(app):
    app.register_blueprint(soc)
    with app.app_context():
        db = get_db()
        db.executescript('''
        CREATE TABLE IF NOT EXISTS soc_observations (
            source TEXT PRIMARY KEY, snapshot TEXT NOT NULL,
            state TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS soc_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule TEXT NOT NULL, severity TEXT NOT NULL,
            subject TEXT NOT NULL, evidence TEXT NOT NULL,
            source TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'New',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_by INTEGER REFERENCES users(id),
            reviewed_at TEXT, incident_id INTEGER REFERENCES incidents(id)
        );
        CREATE INDEX IF NOT EXISTS soc_events_status ON soc_events(status,id);
        ''')
        db.commit()


def watch_directory():
    return Path(current_app.instance_path) / 'soc-watch'


def file_snapshot(directory):
    """Only small regular files immediately inside the dedicated lab directory."""
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise OSError('Watch directory must be a real directory')
    result = {}
    # Opening relative to the directory FD prevents a changed path redirecting reads.
    dfd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.scandir(dfd) as entries:
            for i, entry in enumerate(entries):
                if i >= 100:
                    raise OSError('Watch directory limit: 100 entries')
                if not entry.is_file(follow_symlinks=False):
                    continue
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
                with os.fdopen(fd, 'rb') as f:
                    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                        raise OSError('Not a regular file')
                    content = f.read(1024 * 1024 + 1)
                    if len(content) > 1024 * 1024:
                        raise OSError('Watch file limit: 1 MiB per file')
                    result[entry.name] = hashlib.sha256(content).hexdigest()
    finally:
        os.close(dfd)
    return result


def port_snapshot():
    # psutil only reports sockets visible to this unprivileged account on Linux.
    return {f'{c.laddr.ip}:{c.laddr.port}' if ':' not in c.laddr.ip else
            f'[{c.laddr.ip}]:{c.laddr.port}': 'LISTEN'
            for c in psutil.net_connections(kind='tcp')
            if c.status == psutil.CONN_LISTEN and c.laddr}


def add_event(db, rule, severity, subject, evidence, source='local'):
    db.execute('''INSERT INTO soc_events(rule,severity,subject,evidence,source)
                  VALUES (?,?,?,?,?)''', (rule,severity,subject,evidence,source))


def compare_snapshots(db, source, current):
    """First reading is a baseline; subsequent changes are recorded once."""
    row = db.execute('SELECT snapshot FROM soc_observations WHERE source=?', (source,)).fetchone()
    old = json.loads(row['snapshot']) if row else None
    count = 0
    if old is not None:
        for key in sorted(current.keys() - old.keys()):
            if source == 'files':
                add_event(db,'FILE_CREATED','Medium',key,'SHA-256: '+current[key])
            elif source == 'ports':
                add_event(db,'TCP_LISTENER_NEW','Medium',key,'New locally visible listening TCP socket; verify expected service.')
            else:
                add_event(db,'APP_LOGIN_THRESHOLD','High',key,'At least five recent failed SENTINEL login attempts.')
            count += 1
        if source == 'files':
            for key in sorted(old.keys() - current.keys()):
                add_event(db,'FILE_REMOVED','Medium',key,'Previous SHA-256: '+old[key]); count += 1
            for key in sorted(current.keys() & old.keys()):
                if current[key] != old[key]:
                    add_event(db,'FILE_CHANGED','High',key,'Previous SHA-256: '+old[key]+'\nObserved SHA-256: '+current[key]); count += 1
    elif source == 'logins':
        # Active failures should be detected even on the first scan.
        for key in sorted(current):
            add_event(db,'APP_LOGIN_THRESHOLD','High',key,'At least five recent failed SENTINEL login attempts.'); count += 1
    db.execute('''INSERT INTO soc_observations(source,snapshot,state) VALUES (?,?,'OK')
                  ON CONFLICT(source) DO UPDATE SET snapshot=excluded.snapshot,state='OK',
                  updated_at=CURRENT_TIMESTAMP''',(source,json.dumps(current,sort_keys=True)))
    return count


def scan_security():
    db = get_db()
    # Serialize scans to avoid duplicate observations. No network traffic is sent.
    db.execute('BEGIN IMMEDIATE')
    count = 0
    try:
        for source, collector in [('files',lambda: file_snapshot(watch_directory())),('ports',port_snapshot)]:
            try:
                observed = collector()
            except (OSError, psutil.Error, ValueError):
                # Preserve previous snapshot on error. If no baseline exists, do not
                # insert an empty one that would produce false positives on recovery.
                db.execute("UPDATE soc_observations SET state='Unavailable',updated_at=CURRENT_TIMESTAMP WHERE source=?",(source,))
                continue
            count += compare_snapshots(db,source,observed)
        failures = {r['username']: True for r in db.execute(
            'SELECT username FROM login_failures WHERE count>=5 AND expires>?',(int(time.time()),))}
        count += compare_snapshots(db,'logins',failures)
        db.commit()
    except Exception:
        db.rollback(); raise
    return count


@soc.cli.command('scan')
def scan_cli():
    count = scan_security()
    click.echo(f'Security scan complete. New events: {count}')
    for name in ('files','ports','logins'):
        row = get_db().execute('SELECT state FROM soc_observations WHERE source=?',(name,)).fetchone()
        click.echo(f'{name}: {row[0] if row else "Unavailable"}')
    click.echo('TCP visibility may be incomplete without elevated privileges. No sudo needed.')


@soc.get('/soc')
def index():
    db = get_db()
    status = request.args.get('status','All')
    if status not in ('All','New','Acknowledged','Escalated'): abort(400)
    events = db.execute('SELECT * FROM soc_events'+(' WHERE status=?' if status!='All' else '')+
                        ' ORDER BY id DESC LIMIT 200',(status,) if status!='All' else ()).fetchall()
    totals = {r['status']:r['n'] for r in db.execute('SELECT status,count(*) n FROM soc_events GROUP BY status')}
    observations = {r['source']:r for r in db.execute('SELECT * FROM soc_observations')}
    listeners = sorted(json.loads(observations['ports']['snapshot'])) if 'ports' in observations else []
    return render_template('soc.html',events=events,totals=totals,observations=observations,
                           listeners=listeners,status=status,csrf=session.get('csrf',''))


@soc.post('/soc/scan')
def scan_web():
    verify_csrf()
    scan_security()
    return redirect(url_for('soc.index'))


@soc.post('/soc/<int:event_id>/acknowledge')
def acknowledge(event_id):
    verify_csrf()
    db = get_db()
    result = db.execute("UPDATE soc_events SET status='Acknowledged',reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=? AND status='New'",(g.user['id'],event_id))
    if result.rowcount != 1: db.rollback(); abort(409)
    db.commit()
    return redirect(url_for('soc.index'))


@soc.post('/soc/<int:event_id>/escalate')
def escalate(event_id):
    verify_csrf()
    db = get_db()
    db.execute('BEGIN IMMEDIATE')
    try:
        event = db.execute('SELECT * FROM soc_events WHERE id=?',(event_id,)).fetchone()
        if event is None: abort(404)
        if event['incident_id'] is not None: abort(409)
        incident = db.execute('INSERT INTO incidents(title,severity) VALUES (?,?)',
                              (f"SOC #{event_id}: {event['rule']} · {event['subject']}"[:200],event['severity']))
        db.execute("UPDATE soc_events SET status='Escalated',incident_id=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=?",(incident.lastrowid,g.user['id'],event_id))
        db.commit()
    except Exception:
        db.rollback(); raise
    return redirect(url_for('soc.index'))
