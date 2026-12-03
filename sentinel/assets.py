"""Authorized lab asset inventory and maintenance history."""
import platform
import socket
import shutil
import subprocess
import sqlite3
import psutil
from flask import Blueprint, abort, g, render_template, request, redirect, session, url_for
from .auth import verify_csrf
from .database import get_db

assets = Blueprint('assets', __name__)
EDITORS = frozenset(('admin', 'technician'))
STATES = ('Active', 'Maintenance', 'Retired', 'Unknown')
KINDS = ('Workstation', 'Server', 'Network device', 'Other')


def init_assets(app):
    app.register_blueprint(assets)
    with app.app_context():
        db = get_db()
        db.execute('BEGIN IMMEDIATE')
        try:
            columns = {r['name'] for r in db.execute('PRAGMA table_info(assets)')}
            for name, declaration in {
                'asset_type': "TEXT NOT NULL DEFAULT 'Other'",
                'owner': "TEXT NOT NULL DEFAULT ''",
                'location': "TEXT NOT NULL DEFAULT ''",
                'cpu': "TEXT NOT NULL DEFAULT ''",
                'ram_gib': 'REAL', 'disk_gib': 'REAL',
                'is_local': 'INTEGER NOT NULL DEFAULT 0',
            }.items():
                if name not in columns:
                    db.execute(f'ALTER TABLE assets ADD COLUMN {name} {declaration}')
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS one_local_asset ON assets(is_local) WHERE is_local=1')
            if 'asset_id' not in {r['name'] for r in db.execute('PRAGMA table_info(tickets)')}:
                db.execute('ALTER TABLE tickets ADD COLUMN asset_id INTEGER REFERENCES assets(id)')
            db.execute('CREATE INDEX IF NOT EXISTS ticket_asset_idx ON tickets(asset_id)')
            db.execute('''CREATE TABLE IF NOT EXISTS asset_maintenance (
                id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES assets(id),
                author TEXT NOT NULL, note TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
            db.execute('''CREATE TABLE IF NOT EXISTS asset_software (
                asset_id INTEGER NOT NULL REFERENCES assets(id), name TEXT NOT NULL,
                version TEXT NOT NULL, PRIMARY KEY(asset_id, name))''')
            db.commit()
        except Exception:
            db.rollback()
            raise


def editor():
    if g.user['role'] not in EDITORS:
        abort(403)
    verify_csrf()


def field(name, limit=120, required=False):
    value = request.form.get(name, '').strip()
    if len(value) > limit or (required and not value):
        abort(400)
    return value


def get_asset(asset_id):
    row = get_db().execute('SELECT * FROM assets WHERE id=?', (asset_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def form_values():
    name = field('hostname', required=True)
    kind = field('asset_type')
    state = field('status')
    if kind not in KINDS or state not in STATES:
        abort(400)
    return name, field('operating_system'), state, kind, field('owner'), field('location')


def local_inventory():
    """Read only this host; no network scanning or elevated permissions."""
    try:
        os_name = platform.freedesktop_os_release().get('PRETTY_NAME', platform.system())
    except OSError:
        os_name = platform.system()
    return (socket.gethostname(), os_name, platform.processor() or platform.machine(),
            round(psutil.virtual_memory().total / 1024**3, 2),
            round(shutil.disk_usage('/').total / 1024**3, 2))


def installed_packages():
    result = subprocess.run(['dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${db:Status-Status}\n'],
                            capture_output=True, text=True, timeout=15, check=True)
    packages = {}
    for line in result.stdout.splitlines():
        parts = line.split('\t')
        if len(parts) == 3 and parts[2] == 'installed':
            packages[parts[0]] = parts[1]
    return sorted(packages.items())


@assets.get('/assets')
def index():
    rows = get_db().execute('SELECT * FROM assets ORDER BY id DESC').fetchall()
    return render_template('assets.html', rows=rows, kinds=KINDS, states=STATES,
                           can_edit=g.user['role'] in EDITORS, csrf=session['csrf'])


@assets.post('/assets')
def create():
    editor()
    db = get_db()
    db.execute('INSERT INTO assets(hostname,operating_system,status,asset_type,owner,location) VALUES (?,?,?,?,?,?)', form_values())
    db.commit()
    return redirect(url_for('assets.index'))


@assets.post('/assets/local')
def import_local():
    editor()
    data = local_inventory()
    db = get_db()
    db.execute('BEGIN IMMEDIATE')
    try:
        row = db.execute('SELECT id FROM assets WHERE is_local=1').fetchone()
        if row:
            asset_id = row['id']
            db.execute('UPDATE assets SET hostname=?,operating_system=?,cpu=?,ram_gib=?,disk_gib=? WHERE id=?', (*data, asset_id))
        else:
            asset_id = db.execute('''INSERT INTO assets(hostname,operating_system,cpu,ram_gib,disk_gib,is_local,asset_type,status)
                VALUES (?,?,?,?,?,1,'Workstation','Active')''', data).lastrowid
        db.commit()
    except Exception:
        db.rollback()
        raise
    return redirect(url_for('assets.detail', asset_id=asset_id))


@assets.get('/assets/<int:asset_id>')
def detail(asset_id):
    row = get_asset(asset_id)
    db = get_db()
    query = request.args.get('q', '').strip()[:120]
    packages = db.execute('SELECT * FROM asset_software WHERE asset_id=? AND instr(lower(name), lower(?))>0 ORDER BY name LIMIT 100', (asset_id, query)).fetchall()
    count = db.execute('SELECT count(*) FROM asset_software WHERE asset_id=?', (asset_id,)).fetchone()[0]
    tickets = db.execute('SELECT * FROM tickets WHERE asset_id=? ORDER BY id DESC', (asset_id,)).fetchall()
    unlinked = db.execute('SELECT id,title FROM tickets WHERE asset_id IS NULL ORDER BY id DESC LIMIT 100').fetchall()
    maintenance = db.execute('SELECT * FROM asset_maintenance WHERE asset_id=? ORDER BY id DESC', (asset_id,)).fetchall()
    return render_template('asset_detail.html', asset=row, packages=packages, count=count, query=query,
                           tickets=tickets, unlinked=unlinked, maintenance=maintenance, kinds=KINDS, states=STATES,
                           can_edit=g.user['role'] in EDITORS, csrf=session['csrf'])


@assets.post('/assets/<int:asset_id>/edit')
def edit(asset_id):
    editor()
    get_asset(asset_id)
    db = get_db()
    db.execute('UPDATE assets SET hostname=?,operating_system=?,status=?,asset_type=?,owner=?,location=? WHERE id=?', (*form_values(), asset_id))
    db.commit()
    return redirect(url_for('assets.detail', asset_id=asset_id))


@assets.post('/assets/<int:asset_id>/maintenance')
def add_maintenance(asset_id):
    editor()
    get_asset(asset_id)
    note = field('note', 2000, True)
    db = get_db()
    db.execute('INSERT INTO asset_maintenance(asset_id,author,note) VALUES (?,?,?)', (asset_id, g.user['username'], note))
    db.commit()
    return redirect(url_for('assets.detail', asset_id=asset_id))


@assets.post('/assets/<int:asset_id>/software')
def refresh_software(asset_id):
    editor()
    if not get_asset(asset_id)['is_local']:
        abort(400)
    try:
        packages = installed_packages()
    except (OSError, subprocess.SubprocessError):
        abort(503, 'Local package inventory unavailable; previous inventory preserved.')
    db = get_db()
    with db:
        db.execute('DELETE FROM asset_software WHERE asset_id=?', (asset_id,))
        db.executemany('INSERT INTO asset_software(asset_id,name,version) VALUES (?,?,?)', [(asset_id, n, v) for n,v in packages])
    return redirect(url_for('assets.detail', asset_id=asset_id))


@assets.post('/assets/<int:asset_id>/link')
def link_ticket(asset_id):
    editor()
    get_asset(asset_id)
    ticket_id = request.form.get('ticket_id', type=int)
    if not ticket_id or ticket_id < 1:
        abort(400)
    db = get_db()
    result = db.execute('UPDATE tickets SET asset_id=? WHERE id=? AND asset_id IS NULL', (asset_id, ticket_id))
    if result.rowcount != 1:
        db.rollback()
        abort(409, 'Ticket unavailable or already linked.')
    db.commit()
    return redirect(url_for('assets.detail', asset_id=asset_id))


@assets.post('/assets/<int:asset_id>/unlink/<int:ticket_id>')
def unlink_ticket(asset_id, ticket_id):
    editor()
    get_asset(asset_id)
    db = get_db()
    result = db.execute('UPDATE tickets SET asset_id=NULL WHERE id=? AND asset_id=?', (ticket_id, asset_id))
    if result.rowcount != 1:
        db.rollback()
        abort(404)
    db.commit()
    return redirect(url_for('assets.detail', asset_id=asset_id))
