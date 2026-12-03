"""Incident case management for authorized local lab investigations."""
from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for, Response
from .auth import verify_csrf
from .database import get_db

incidents = Blueprint('incidents', __name__)
STATES = ('Open', 'Investigating', 'Contained', 'Recovered', 'Closed')
SEVERITIES = ('Low', 'Medium', 'High', 'Critical')
TRANSITIONS = {state: (STATES[i+1],) if i+1 < len(STATES) else ('Investigating',)
               for i, state in enumerate(STATES)}


def init_incidents(app):
    app.register_blueprint(incidents)
    with app.app_context():
        db = get_db()
        db.execute('BEGIN IMMEDIATE')
        try:
            columns = {r['name'] for r in db.execute('PRAGMA table_info(incidents)')}
            if 'assignee_id' not in columns:
                db.execute('ALTER TABLE incidents ADD COLUMN assignee_id INTEGER REFERENCES users(id)')
            db.execute('''CREATE TABLE IF NOT EXISTS incident_timeline (
                id INTEGER PRIMARY KEY, incident_id INTEGER NOT NULL REFERENCES incidents(id),
                actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
            db.execute('CREATE INDEX IF NOT EXISTS incident_timeline_idx ON incident_timeline(incident_id,id)')
            db.commit()
        except Exception:
            db.rollback(); raise


def case_row(case_id):
    row = get_db().execute('''SELECT i.*, u.username AS assignee FROM incidents i
        LEFT JOIN users u ON i.assignee_id=u.id WHERE i.id=?''',(case_id,)).fetchone()
    if row is None: abort(404)
    return row


def log(db, case_id, action, detail):
    db.execute('INSERT INTO incident_timeline(incident_id,actor,action,detail) VALUES (?,?,?,?)',
               (case_id,g.user['username'],action,detail))


def field(name, limit, required=True):
    value = request.form.get(name,'').strip()
    if len(value)>limit or (required and not value): abort(400)
    return value


def evidence(case_id):
    return get_db().execute('SELECT * FROM soc_events WHERE incident_id=? ORDER BY id',(case_id,)).fetchall()


def timeline(case_id):
    return get_db().execute('SELECT * FROM incident_timeline WHERE incident_id=? ORDER BY id',(case_id,)).fetchall()


@incidents.get('/incidents')
def index():
    state = request.args.get('status','All')
    if state not in ('All',*STATES): abort(400)
    db = get_db()
    rows = db.execute('''SELECT i.*,u.username AS assignee FROM incidents i LEFT JOIN users u ON i.assignee_id=u.id'''+
        (' WHERE i.status=?' if state!='All' else '')+' ORDER BY i.id DESC LIMIT 200', (state,) if state!='All' else ()).fetchall()
    totals = {r['status']:r['n'] for r in db.execute('SELECT status,COUNT(*) n FROM incidents GROUP BY status')}
    return render_template('incidents.html',cases=rows,totals=totals,states=STATES,severities=SEVERITIES,status=state,csrf=session['csrf'])


@incidents.post('/incidents')
def create():
    verify_csrf()
    title, severity = field('title',200), field('severity',20)
    if severity not in SEVERITIES: abort(400)
    db = get_db()
    with db:
        cid = db.execute('INSERT INTO incidents(title,severity) VALUES (?,?)',(title,severity)).lastrowid
        log(db,cid,'Created','Manually registered investigation')
    return redirect(url_for('incidents.detail',case_id=cid))


@incidents.get('/incidents/<int:case_id>')
def detail(case_id):
    case=case_row(case_id)
    users=get_db().execute("SELECT id,username FROM users WHERE role IN ('admin','analyst') ORDER BY username").fetchall()
    return render_template('incident_detail.html',case=case,events=evidence(case_id),history=timeline(case_id),
        users=users,severities=SEVERITIES,next_states=TRANSITIONS.get(case['status'],()),csrf=session['csrf'])


@incidents.post('/incidents/<int:case_id>/update')
def update(case_id):
    verify_csrf()
    severity=field('severity',20)
    assignee=field('assignee',20,False)
    if severity not in SEVERITIES: abort(400)
    if assignee and (not assignee.isascii() or not assignee.isdecimal() or len(assignee)>18): abort(400)
    db=get_db()
    with db:
        db.execute('BEGIN IMMEDIATE')
        case=case_row(case_id)
        if case['status']=='Closed': abort(409)
        user=db.execute("SELECT id,username FROM users WHERE id=? AND role IN ('admin','analyst')",(int(assignee),)).fetchone() if assignee else None
        if assignee and user is None: abort(400)
        new_id=user['id'] if user else None
        if severity!=case['severity']:
            log(db,case_id,'Severity changed',f"{case['severity']} → {severity}")
        if new_id!=case['assignee_id']:
            log(db,case_id,'Assignment changed',f"{case['assignee'] or 'Unassigned'} → {user['username'] if user else 'Unassigned'}")
        db.execute('UPDATE incidents SET severity=?,assignee_id=? WHERE id=?',(severity,new_id,case_id))
    return redirect(url_for('incidents.detail',case_id=case_id))


@incidents.post('/incidents/<int:case_id>/transition')
def transition(case_id):
    verify_csrf()
    target=field('status',20)
    reason=field('reason',2000)
    db=get_db()
    with db:
        db.execute('BEGIN IMMEDIATE')
        case=case_row(case_id)
        if target not in TRANSITIONS.get(case['status'],()): abort(409)
        db.execute('UPDATE incidents SET status=? WHERE id=?',(target,case_id))
        log(db,case_id,'Status changed',f"{case['status']} → {target}\n{reason}")
    return redirect(url_for('incidents.detail',case_id=case_id))


@incidents.post('/incidents/<int:case_id>/notes')
def note(case_id):
    verify_csrf()
    body=field('note',4000)
    db=get_db()
    with db:
        db.execute('BEGIN IMMEDIATE')
        case=case_row(case_id)
        if case['status']=='Closed': abort(409)
        log(db,case_id,'Investigation note',body)
    return redirect(url_for('incidents.detail',case_id=case_id))


@incidents.get('/incidents/<int:case_id>/report')
def report(case_id):
    case=case_row(case_id)
    lines=['SENTINEL | LOCAL LAB INCIDENT REPORT',f"Incident #{case_id}: {case['title']}",
           f"Created (UTC): {case['created_at']}",f"Status: {case['status']}",f"Severity: {case['severity']}",
           f"Assigned: {case['assignee'] or 'Unassigned'}",'', 'LINKED SECURITY OBSERVATIONS',
           'Observations are not proof of compromise.']
    for event in evidence(case_id):
        lines.extend([f"#{event['id']} | {event['created_at']} UTC | {event['rule']} | {event['severity']}",event['subject'],event['evidence'],''])
    lines.append('INVESTIGATION TIMELINE (UTC)')
    for row in timeline(case_id):
        lines.extend([f"{row['created_at']} | {row['actor']} | {row['action']}",row['detail'],''])
    lines.extend(['Internal lab record; review and redact before sharing.',''])
    return Response('\n'.join(lines),content_type='text/plain; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="incident-{case_id}.txt"'})
