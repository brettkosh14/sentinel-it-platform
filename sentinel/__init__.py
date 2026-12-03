from .health import init_health
import os
from .monitoring import monitor
import secrets

from flask import (
    Flask, jsonify, render_template, request,
    redirect, url_for, session, abort
)

from .database import get_db, close_db, init_db
from .auth import init_auth, verify_csrf, STAFF
from .assets import init_assets
from .soc import init_soc
from .incidents import init_incidents
from .remediation import init_remediation
from .backups import init_backups
from .audit import init_audit
from flask import g


def create_app(test_config=None):
    app = Flask(__name__)

    app.config.update(
        DATABASE=os.path.join(app.instance_path, "sentinel.db"),
        SECRET_KEY=secrets.token_hex(32),
        TRUSTED_HOSTS=["127.0.0.1", "localhost"]
    )

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, mode=0o700, exist_ok=True)
    os.chmod(app.instance_path, 0o700)
    app.teardown_appcontext(close_db)

    with app.app_context():
        init_db()

    @app.get("/")
    def dashboard():
        db = get_db()

        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(32)

        is_staff = g.user['role'] in STAFF
        scope = "" if is_staff else " WHERE owner_id = ?"
        args = () if is_staff else (g.user['id'],)
        rows = db.execute("SELECT * FROM tickets" + scope + " ORDER BY id DESC", args).fetchall()
        stats = {
            "assets": db.execute("SELECT COUNT(*) FROM assets").fetchone()[0] if is_staff else 0,
            "incidents": db.execute("SELECT COUNT(*) FROM incidents WHERE status != 'Closed'").fetchone()[0] if is_staff else 0,
            "tickets": sum(row['status'] != 'Resolved' for row in rows),
            "resolved": sum(row['status'] == 'Resolved' for row in rows)
        }
        tickets = rows

        return render_template(
            "dashboard.html",
            stats=stats,
            tickets=tickets,
            csrf=session["csrf"]
        )

    @app.post("/tickets")
    def create_ticket():
        verify_csrf()
        title = request.form.get("title", "").strip()
        priority = request.form.get("priority", "Medium")

        if not title or len(title) > 200:
            abort(400)

        if priority not in ("Low", "Medium", "High", "Critical"):
            abort(400)

        db = get_db()
        db.execute(
            "INSERT INTO tickets (title, priority, owner_id) VALUES (?, ?, ?)",
            (title, priority, g.user["id"])
        )
        db.commit()

        return redirect(url_for("dashboard"))

    @app.post("/tickets/<int:ticket_id>/status")
    def update_ticket(ticket_id):
        verify_csrf()
        status = request.form.get("status")

        if status not in ("Open", "In Progress", "Resolved"):
            abort(400)

        db = get_db()
        result = db.execute(
            "UPDATE tickets SET status = ? WHERE id = ?",
            (status, ticket_id)
        )

        if result.rowcount == 0:
            abort(404)

        db.commit()
        return redirect(url_for("dashboard"))

    @app.get("/api/health")
    def health():
        get_db().execute("SELECT 1")
        return jsonify(
            status="operational",
            application="SENTINEL",
            version="0.4.0"
        )

    app.register_blueprint(monitor)

    init_health(app)
    init_auth(app)
    init_assets(app)
    init_soc(app)
    init_incidents(app)
    init_remediation(app)
    init_backups(app)
    init_audit(app)

    return app
