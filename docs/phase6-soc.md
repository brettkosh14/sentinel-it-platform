# Phase 6 — Security Operations Center

Local defensive lab module. Run from the repository root using the existing virtual environment. Stop the server and health timer, verify a clean Git tree and back up instance/sentinel.db before applying the upgrade. Run `python /path/to/apply_phase6.py`, then `python -m unittest discover -s tests -v`. Start `python run.py` and visit `/soc` as admin or analyst. No new dependencies, no root privileges, no remote scanning. The installer modifies source only; table creation happens on app initialization. The database and watch files remain ignored by Git.

## Demonstrate file integrity monitoring

Create `instance/soc-watch/demo.txt` with harmless contents before first scan. Run `python -m flask --app run soc scan`. Change the file and scan again. A FILE_CHANGED event should appear with both SHA-256 values. A third scan with no change produces no new file event. Acknowledge and escalate the event to an incident. This is a controlled test, not evidence of an attack.

## Rules and limitations

- FILE_CREATED, FILE_CHANGED, FILE_REMOVED: immediate regular files in instance/soc-watch, no symlinks; at most 100 entries, 1 MiB each. The first scan establishes a baseline; subsequent successful scans advance it. File contents are not stored. This is observation-based, not an immutable trusted baseline.
- TCP_LISTENER_NEW: locally visible TCP listening sockets, not active scanning; may be incomplete without privileges. First scan establishes a baseline. Does not prove malicious activity. No UDP or remote monitoring.
- APP_LOGIN_THRESHOLD: reads the Phase 4 current login-failure counters, detects at least five failures during an active cooldown; short-lived events can be missed between scans. Only SENTINEL logins, not Linux journal or SSH events. No passwords recorded.
- Collector failure preserves previous snapshot; no baseline is shown as not collected. Explicit scan only, no background timer added in this phase. Events retained in SQLite; latest 200 matching events shown. No automatic response, no MITRE mappings yet. Incident lifecycle UI is planned in Phase 7.
- Admin/analyst access enforced by Phase 4 server-side policy; POST actions require CSRF token. Keep the app bound to localhost. CLI assumes trusted local user.
