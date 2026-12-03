import json
import shutil
import subprocess
import psutil

from flask import Blueprint, render_template
from .database import get_db

health = Blueprint("infra_health", __name__, cli_group="health")


def command(args):
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.returncode, result.stdout.strip()

    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def service_status(name):
    code, output = command([
        "systemctl", "show", name,
        "--property=LoadState",
        "--property=ActiveState"
    ])

    if code != 0:
        return "Unknown"

    values = dict(
        line.split("=", 1)
        for line in output.splitlines()
        if "=" in line
    )

    if values.get("LoadState") != "loaded":
        return "Unknown"

    return (
        "Healthy"
        if values.get("ActiveState") == "active"
        else "Failed"
    )


def resource_status(value, threshold):
    return "Failed" if value >= threshold else "Healthy"


def observe():
    cpu = psutil.cpu_percent(interval=0.2)
    memory = psutil.virtual_memory().percent

    disk = shutil.disk_usage("/")
    disk_percent = round(
        disk.used / disk.total * 100, 1
    )

    dns_code, _ = command([
        "getent", "ahostsv4", "example.com"
    ])

    dns = (
        "Unknown" if dns_code is None else
        "Healthy" if dns_code == 0 else "Failed"
    )

    return [
        {
            "rule": "cpu",
            "name": "CPU utilization",
            "value": f"{cpu}%",
            "state": resource_status(cpu, 95),
            "priority": "Medium"
        },
        {
            "rule": "memory",
            "name": "Memory utilization",
            "value": f"{memory}%",
            "state": resource_status(memory, 90),
            "priority": "High"
        },
        {
            "rule": "disk",
            "name": "Disk utilization",
            "value": f"{disk_percent}%",
            "state": resource_status(disk_percent, 90),
            "priority": "High"
        },
        {
            "rule": "dns",
            "name": "Hostname resolution",
            "value": dns,
            "state": dns,
            "priority": "High"
        },
        {
            "rule": "adguard",
            "name": "AdGuard Home",
            "value": service_status("AdGuardHome.service"),
            "state": service_status("AdGuardHome.service"),
            "priority": "High"
        },
        {
            "rule": "networkmanager",
            "name": "NetworkManager",
            "value": service_status("NetworkManager.service"),
            "state": service_status("NetworkManager.service"),
            "priority": "Critical"
        }
    ]


def init_health(app):
    app.register_blueprint(health)

    with app.app_context():
        db = get_db()

        db.executescript("""
            CREATE TABLE IF NOT EXISTS health_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS alerts (
                rule TEXT PRIMARY KEY,
                message TEXT NOT NULL,
                status TEXT NOT NULL,
                ticket_id INTEGER,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)

        db.commit()


def record_checks(checks):
    db = get_db()

    db.execute("BEGIN IMMEDIATE")

    db.execute(
        "INSERT INTO health_history (snapshot) VALUES (?)",
        (json.dumps(checks),)
    )

    created = 0

    for check in checks:
        existing = db.execute(
            "SELECT * FROM alerts WHERE rule = ?",
            (check["rule"],)
        ).fetchone()

        if check["state"] == "Failed":

            if existing and existing["status"] == "Active":
                continue

            message = (
                f"[AUTO] {check['name']}: "
                f"{check['value']}"
            )

            ticket = db.execute(
                """
                INSERT INTO tickets (title, priority)
                VALUES (?, ?)
                """,
                (message, check["priority"])
            )

            db.execute("""
                INSERT INTO alerts
                    (rule, message, status, ticket_id)
                VALUES (?, ?, 'Active', ?)
                ON CONFLICT(rule) DO UPDATE SET
                    message = excluded.message,
                    status = 'Active',
                    ticket_id = excluded.ticket_id,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                check["rule"],
                message,
                ticket.lastrowid
            ))

            created += 1

        elif check["state"] == "Healthy":

            db.execute("""
                UPDATE alerts
                SET status = 'Recovered',
                    updated_at = CURRENT_TIMESTAMP
                WHERE rule = ? AND status = 'Active'
            """, (check["rule"],))

    db.execute("""
        DELETE FROM health_history
        WHERE id NOT IN (
            SELECT id FROM health_history
            ORDER BY id DESC LIMIT 1000
        )
    """)

    db.commit()
    return created


@health.cli.command("scan")
def scan():
    checks = observe()
    created = record_checks(checks)

    for check in checks:
        print(
            f"{check['name']}: "
            f"{check['value']} [{check['state']}]"
        )

    print(f"\nNew support tickets: {created}")


@health.get("/health-center")
def center():
    db = get_db()

    latest = db.execute("""
        SELECT * FROM health_history
        ORDER BY id DESC LIMIT 1
    """).fetchone()

    alerts = db.execute("""
        SELECT * FROM alerts
        ORDER BY status, updated_at DESC
    """).fetchall()

    return render_template(
        "health_center.html",
        checks=json.loads(latest["snapshot"]) if latest else [],
        last_scan=latest["created_at"] if latest else None,
        alerts=alerts
    )
