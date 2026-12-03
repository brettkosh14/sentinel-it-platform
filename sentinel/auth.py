"""Local authentication and authorization for SENTINEL."""
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

import click
from flask import (Blueprint, abort, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .database import get_db

ROLES = ('employee', 'technician', 'analyst', 'admin')
STAFF = frozenset(ROLES[1:])
ALL = frozenset(ROLES)
POLICY = {
    'dashboard': ALL,
    'create_ticket': ALL,
    'update_ticket': STAFF,
    'monitor.dashboard': STAFF,
    'monitor.metrics': STAFF,
    'infra_health.center': STAFF,
    'auth.logout': ALL,
    'assets.index': STAFF,
    'soc.index': frozenset(('admin', 'analyst')),
    'incidents.index': frozenset(('admin', 'analyst')),
    'remediation.index': STAFF,
    'remediation.submit': frozenset(('admin','technician')),
    'remediation.approve': frozenset(('admin',)),
    'remediation.reject': frozenset(('admin',)),
    'backups.index': frozenset(('admin',)),
    'audit.index': frozenset(('admin',)),
    'backups.action': frozenset(('admin',)),
    'incidents.create': frozenset(('admin', 'analyst')),
    'incidents.detail': frozenset(('admin', 'analyst')),
    'incidents.update': frozenset(('admin', 'analyst')),
    'incidents.transition': frozenset(('admin', 'analyst')),
    'incidents.note': frozenset(('admin', 'analyst')),
    'incidents.report': frozenset(('admin', 'analyst')),
    'soc.scan_web': frozenset(('admin', 'analyst')),
    'soc.acknowledge': frozenset(('admin', 'analyst')),
    'soc.escalate': frozenset(('admin', 'analyst')),
    'assets.detail': STAFF,
    'assets.create': frozenset(('admin', 'technician')),
    'assets.import_local': frozenset(('admin', 'technician')),
    'assets.edit': frozenset(('admin', 'technician')),
    'assets.add_maintenance': frozenset(('admin', 'technician')),
    'assets.refresh_software': frozenset(('admin', 'technician')),
    'assets.link_ticket': frozenset(('admin', 'technician')),
    'assets.unlink_ticket': frozenset(('admin', 'technician')),
}
PUBLIC = {'auth.login', 'static', 'health'}
DUMMY_HASH = None
bp = Blueprint('auth', __name__, cli_group='users')


def normalize(name):
    return name.strip().lower()


def valid_name(name):
    return bool(re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,31}', name))


def create_user(username, password, role):
    username = normalize(username)
    if not valid_name(username):
        raise ValueError('Username must be 3–32 letters, digits, dots, underscores or hyphens.')
    if not 12 <= len(password) <= 128:
        raise ValueError('Password must be 12–128 characters.')
    if role not in ROLES:
        raise ValueError('Invalid role.')
    db = get_db()
    db.execute('INSERT INTO users(username,password_hash,role) VALUES (?,?,?)',
               (username, generate_password_hash(password), role))
    db.commit()


def persistent_key(directory):
    """Publish a complete private key atomically, even during simultaneous startup."""
    path = Path(directory) / 'session.key'
    if not path.exists():
        fd, temp = tempfile.mkstemp(prefix='.session-', dir=directory)
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(secrets.token_hex(32))
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
        finally:
            os.unlink(temp)
    key = path.read_text().strip()
    if not re.fullmatch(r'[0-9a-f]{64}', key):
        raise RuntimeError('Invalid session key; inspect instance/session.key.')
    return key


def init_auth(app):
    if not app.testing:
        app.config['SECRET_KEY'] = persistent_key(app.instance_path)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      PERMANENT_SESSION_LIFETIME=1800, MAX_CONTENT_LENGTH=65536)
    app.register_blueprint(bp)
    with app.app_context():
        db = get_db()
        db.execute('BEGIN IMMEDIATE')
        try:
            db.execute('''CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('employee','technician','analyst','admin'))
            )''')
            db.execute('''CREATE TABLE IF NOT EXISTS login_failures (
                username TEXT PRIMARY KEY, count INTEGER NOT NULL,
                expires INTEGER NOT NULL
            )''')
            if 'owner_id' not in {r['name'] for r in db.execute('PRAGMA table_info(tickets)')}:
                db.execute('ALTER TABLE tickets ADD COLUMN owner_id INTEGER REFERENCES users(id)')
            db.execute('CREATE INDEX IF NOT EXISTS tickets_owner ON tickets(owner_id)')
            db.commit()
        except Exception:
            db.rollback()
            raise

    @app.before_request
    def enforce_permissions():
        g.user = None
        user_id = session.get('user_id')
        if isinstance(user_id, int):
            g.user = get_db().execute('SELECT id,username,role FROM users WHERE id=?',
                                      (user_id,)).fetchone()
        endpoint = request.endpoint
        if endpoint is None or endpoint in PUBLIC:
            return
        if g.user is None:
            if request.method == 'GET' and not request.path.startswith('/api/'):
                return redirect(url_for('auth.login'))
            abort(401)
        if g.user['role'] not in POLICY.get(endpoint, frozenset()):
            abort(403)

    @app.after_request
    def private_response(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        return response


def verify_csrf():
    expected = session.get('csrf', '')
    supplied = request.form.get('csrf', '')
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        abort(403)


@bp.route('/login', methods=['GET', 'POST'])
def login():
    global DUMMY_HASH
    if g.user is not None:
        return redirect(url_for('dashboard'))
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(32)
    error = None
    if request.method == 'POST':
        verify_csrf()
        username = normalize(request.form.get('username', ''))
        password = request.form.get('password', '')
        if not valid_name(username) or len(password) > 128:
            return render_template('login.html', error='Invalid credentials.', csrf=session['csrf']), 401
        db = get_db()
        now = int(time.time())
        db.execute('DELETE FROM login_failures WHERE expires <= ?', (now,))
        db.commit()
        failure = db.execute('SELECT count FROM login_failures WHERE username=?', (username,)).fetchone()
        if failure and failure['count'] >= 5:
            return render_template('login.html', error='Too many attempts. Try again in 5 minutes.',
                                   csrf=session['csrf']), 429
        user = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if DUMMY_HASH is None:
            DUMMY_HASH = generate_password_hash(secrets.token_hex(32))
        correct = check_password_hash(user['password_hash'] if user else DUMMY_HASH, password)
        if not user or not correct:
            db.execute('''INSERT INTO login_failures(username,count,expires) VALUES (?,1,?)
                ON CONFLICT(username) DO UPDATE SET count=count+1, expires=excluded.expires''',
                (username, now+300))
            db.commit()
            error = 'Invalid credentials.'
        else:
            db.execute('DELETE FROM login_failures WHERE username=?', (username,))
            db.commit()
            session.clear()
            session['user_id'] = user['id']
            session['csrf'] = secrets.token_hex(32)
            session.permanent = True
            return redirect(url_for('dashboard'))
    return render_template('login.html', error=error, csrf=session['csrf']), 401 if error else 200


@bp.post('/logout')
def logout():
    verify_csrf()
    session.clear()
    return redirect(url_for('auth.login'))


@bp.cli.command('add')
@click.argument('username')
@click.option('--role', type=click.Choice(ROLES), required=True)
def add_user(username, role):
    import sqlite3
    password = click.prompt('Password (12+ characters)', hide_input=True, confirmation_prompt=True)
    try:
        create_user(username, password, role)
    except (ValueError, sqlite3.IntegrityError) as exc:
        raise click.ClickException('Username already exists or account is invalid.' if isinstance(exc, sqlite3.IntegrityError) else str(exc)) from exc
    click.echo(f'Created {normalize(username)} ({role}).')


@bp.cli.command('list')
def list_users():
    for row in get_db().execute('SELECT username,role FROM users ORDER BY username'):
        click.echo(f"{row['username']}: {row['role']}")
