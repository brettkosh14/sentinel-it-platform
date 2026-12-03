"""Approval-gated maintenance queue for SENTINEL."""
from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from .auth import verify_csrf
from .database import get_db
from .remediation_core import ACTIONS, execute

remediation = Blueprint('remediation', __name__)


def init_remediation(app):
    app.register_blueprint(remediation)
    with app.app_context():
        db = get_db()
        db.execute('''CREATE TABLE IF NOT EXISTS remediation_jobs (
            id INTEGER PRIMARY KEY, action TEXT NOT NULL,
            reason TEXT NOT NULL, requested_by TEXT NOT NULL,
            decided_by TEXT, status TEXT NOT NULL DEFAULT 'Pending',
            result TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            started_at TEXT, completed_at TEXT
        )''')
        db.commit()


@remediation.get('/remediation')
def index():
    rows = get_db().execute('SELECT * FROM remediation_jobs ORDER BY id DESC LIMIT 100').fetchall()
    return render_template('remediation.html', jobs=rows, actions=ACTIONS, csrf=session['csrf'])


@remediation.post('/remediation/request')
def submit():
    verify_csrf()
    action = request.form.get('action', '')
    reason = request.form.get('reason', '').strip()
    if action not in ACTIONS or not 1 <= len(reason) <= 1000:
        abort(400)
    db = get_db()
    db.execute('INSERT INTO remediation_jobs(action,reason,requested_by) VALUES (?,?,?)',
               (action, reason, g.user['username']))
    db.commit()
    return redirect(url_for('remediation.index'))


@remediation.post('/remediation/<int:job_id>/execute')
def approve(job_id):
    verify_csrf()
    if request.form.get('confirm') != 'yes':
        abort(400)
    db = get_db()
    # Claim once in a transaction; commit before touching the OS.
    with db:
        db.execute('BEGIN IMMEDIATE')
        job = db.execute('SELECT * FROM remediation_jobs WHERE id=?', (job_id,)).fetchone()
        if job is None:
            abort(404)
        if job['status'] != 'Pending':
            abort(409)
        if job['action'] not in ACTIONS:
            abort(400)
        db.execute("UPDATE remediation_jobs SET status='Running',decided_by=?,started_at=CURRENT_TIMESTAMP WHERE id=?",
                   (g.user['username'], job_id))
    try:
        ok, output = execute(job['action'])
    except Exception as exc:
        ok, output = False, f'Execution error: {type(exc).__name__}'
    with db:
        db.execute('UPDATE remediation_jobs SET status=?,result=?,completed_at=CURRENT_TIMESTAMP WHERE id=?',
                   ('Succeeded' if ok else 'Failed', output[:4000], job_id))
    return redirect(url_for('remediation.index'))


@remediation.post('/remediation/<int:job_id>/reject')
def reject(job_id):
    verify_csrf()
    db = get_db()
    with db:
        result = db.execute("UPDATE remediation_jobs SET status='Rejected',decided_by=?,completed_at=CURRENT_TIMESTAMP WHERE id=? AND status='Pending'",
                            (g.user['username'], job_id))
        if result.rowcount != 1:
            abort(409)
    return redirect(url_for('remediation.index'))
