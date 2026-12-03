# Phase 9 — Backup and disaster recovery

Apply from a clean, committed Phase 8 repository with the Flask server stopped. Run the full test suite before committing. No new Python packages are needed.

`/backups` is administrator-only. The local CLI provides `python -m flask --app run backups create --keep 10`, `backups list`, `backups verify SNAPSHOT.db`, and `backups drill SNAPSHOT.db` (each with the same Flask prefix).

SQLite's online backup API captures a consistent database snapshot. SHA-256 plus SQLite integrity checks and required-table checks validate it. The recovery drill uses a temporary database and verifies record counts; it never replaces the live database. Retention keeps ten recent snapshots by default, preserving damaged older snapshots for investigation. Backups are private local files under instance/backups; do not commit them or share them. Checksums detect corruption, not an attacker able to change both files. Snapshots are not encrypted and do not include the session key, SOC watched files, source code, external services, or system configuration. Store a protected copy on an independent encrypted device. A local snapshot alone does not protect against disk failure. A full production restore requires a separate offline maintenance procedure and testing.

Optional daily user timer: create a oneshot systemd user service with WorkingDirectory set to the repository and ExecStart pointing to its .venv/bin/python -m flask --app run backups create --keep 10. A timer with OnCalendar=daily and Persistent=true schedules backups while the user systemd manager is available. No privileged service required.
