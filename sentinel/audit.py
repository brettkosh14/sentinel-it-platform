"""Admin audit viewer and structured request logging for the local lab."""
import sqlite3
from flask import Blueprint, current_app, g, render_template, request, session
from .database import get_db
from .audit_core import initialize, record, outcome_for, search

audit = Blueprint('audit', __name__)

# Explicit actions: do not log arbitrary endpoints, request bodies or query strings.
ACTIONS = {
 'auth.login':'auth.login', 'auth.logout':'auth.logout',
 'create_ticket':'ticket.create', 'update_ticket':'ticket.status',
 'assets.create':'asset.create', 'assets.import_local':'asset.import_local',
 'assets.edit':'asset.edit', 'assets.add_maintenance':'asset.maintenance',
 'assets.refresh_software':'asset.software', 'assets.link_ticket':'asset.link',
 'assets.unlink_ticket':'asset.unlink', 'soc.scan_web':'soc.scan',
 'soc.acknowledge':'soc.acknowledge','soc.escalate':'soc.escalate',
 'incidents.create':'incident.create','incidents.update':'incident.update',
 'incidents.transition':'incident.transition','incidents.note':'incident.note',
 'incidents.report':'incident.report', 'remediation.submit':'remediation.request',
 'remediation.approve':'remediation.execute','remediation.reject':'remediation.reject',
 'backups.action':'backup.action', 'audit.index':'audit.view'
}


def write_event(actor, role, action, target='', status=None, outcome='recorded'):
    try:
        record(current_app.config['DATABASE'],actor,role,action,target,status,outcome)
    except (sqlite3.Error, OSError):
        # Never expose secrets or turn a completed repair into a retryable HTTP error.
        current_app.logger.error('SENTINEL audit write failed; inspect database availability.')


def init_audit(app):
    initialize(app.config['DATABASE'])
    app.register_blueprint(audit)

    @app.after_request
    def audit_response(response):
        endpoint=request.endpoint
        status=response.status_code
        denied=status in (401,403,429)
        action=ACTIONS.get(endpoint)
        if request.method != 'POST' and endpoint not in ('incidents.report','audit.index') and not denied:
            return response
        if not action and not (denied and endpoint):
            return response
        action=action or 'access.denied'
        user=g.get('user')
        outcome=outcome_for(status)
        if endpoint == 'auth.login' and request.method == 'POST' and user is None and status == 302:
            uid=session.get('user_id')
            if isinstance(uid,int):
                user=get_db().execute('SELECT username,role FROM users WHERE id=?',(uid,)).fetchone()
                if user is not None: outcome='Authenticated'
        elif endpoint == 'auth.logout' and status == 302 and user is not None and 'user_id' not in session:
            outcome='Signed out'
        if endpoint == 'backups.action' and status < 400:
            op=request.form.get('action')
            if op in ('create','verify','drill'): action='backup.'+op
        target=', '.join(f'{key}={value}' for key,value in sorted((request.view_args or {}).items())
                         if key in ('ticket_id','asset_id','event_id','case_id','job_id') and isinstance(value,int))
        if action=='access.denied': target=endpoint
        write_event(user['username'] if user is not None else 'anonymous',
                    user['role'] if user is not None else 'anonymous',action,target,status,outcome)
        return response


@audit.get('/audit')
def index():
    action=request.args.get('action','')[:80]
    actor=request.args.get('actor','')[:80]
    outcome=request.args.get('outcome','')[:40]
    before=request.args.get('before',type=int)
    db=get_db()
    rows=search(db,action,actor,outcome,100,before)
    return render_template('audit.html', rows=rows, action=action, actor=actor, outcome=outcome,
                           actions=[r[0] for r in db.execute('SELECT DISTINCT action FROM audit_events ORDER BY action')],
                           next_id=rows[-1]['id'] if len(rows)==100 else None,
                           total=db.execute('SELECT COUNT(*) FROM audit_events').fetchone()[0],
                           denied=db.execute("SELECT COUNT(*) FROM audit_events WHERE outcome='Denied'").fetchone()[0])
