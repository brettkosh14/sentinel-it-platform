"""Administrator-only backup console and trusted local CLI."""
import sqlite3
from pathlib import Path
import click
from flask import Blueprint, current_app, render_template, request, session, abort
from .auth import verify_csrf
from .backup_core import BackupStore

backups = Blueprint('backups', __name__, cli_group='backups')
ERRORS = (OSError, ValueError, sqlite3.Error)


def store():
    return BackupStore(current_app.config['DATABASE'], Path(current_app.config['DATABASE']).parent / 'backups')


def init_backups(app):
    app.register_blueprint(backups)


def page(message='', error=False):
    return render_template('backups.html', items=store().list(), message=message, error=error, csrf=session['csrf'])


@backups.get('/backups')
def index():
    return page()


@backups.post('/backups')
def action():
    verify_csrf()
    action = request.form.get('action')
    name = request.form.get('name', '')
    try:
        if action == 'create':
            message = 'Created and verified: ' + store().create()
        elif action == 'verify':
            message = 'Integrity verified. SHA-256: ' + store().verify(name)['sha256']
        elif action == 'drill':
            counts = store().drill(name)
            message = 'Recovery drill passed: ' + ', '.join(f'{k}: {v}' for k,v in counts.items()) + '. Live database unchanged.'
        else:
            abort(400)
    except ERRORS:
        return page('Backup operation failed. Inspect the local backup directory and CLI output.', True), 400
    return page(message)


@backups.cli.command('create')
@click.option('--keep', default=10, type=click.IntRange(1,100))
def create_cli(keep):
    try:
        click.echo('Created and verified: ' + store().create(keep))
    except ERRORS as exc:
        raise click.ClickException(str(exc)) from exc


@backups.cli.command('list')
def list_cli():
    for item in store().list():
        click.echo(f"{item['name']}  {item['size']} bytes")


@backups.cli.command('verify')
@click.argument('name')
def verify_cli(name):
    try:
        click.echo(str(store().verify(name)))
    except ERRORS as exc:
        raise click.ClickException(str(exc)) from exc


@backups.cli.command('drill')
@click.argument('name')
def drill_cli(name):
    try:
        click.echo(f'Recovery drill passed: {store().drill(name)}. Live database unchanged.')
    except ERRORS as exc:
        raise click.ClickException(str(exc)) from exc
