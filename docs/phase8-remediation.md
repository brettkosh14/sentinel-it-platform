# Phase 8: Approval-gated remediation

Prerequisites: clean, tested Phase 7 repository. Keep Flask bound to localhost. Stop Flask and the existing health timer/service, back up instance/sentinel.db, then run apply_phase8.py from the repository root. The installer edits source files only; the next application startup adds a remediation_jobs table. No existing records are deleted.

## Demo workflow

Run `bash scripts/setup_lab.sh` to install and start the dedicated user service. It listens only on 127.0.0.1:18765 and serves a fixed health marker. Run `curl -fsS http://127.0.0.1:18765/health` to verify it. Stop just this demo service with `systemctl --user stop sentinel-lab-demo.service` and verify the endpoint is offline. In SENTINEL `/remediation`, request Restart isolated lab service, supply a reason, and as administrator check the confirmation box and approve execution. Verify the resulting health check and request history. DNS diagnostic invokes getent for example.com; it changes no settings.

Technicians and administrators request actions; analysts have read-only access; employees cannot access this module. Admin approval may be by the requester for this single-user lab (not separation of duties). Jobs are claimed once via a SQLite transaction. Unknown action names are rejected, and there is no shell command field or sudo. A failed or interrupted job is not automatically retried. An interrupted job may remain Running; check the service manually. Command output is bounded and rendered as text. These are local demonstrations, not production automation or real incident containment. Systemd unit trust depends on the local OS user controlling the project files and user units.

## Validation

Run `python -m unittest discover -s tests -v` (10 new tests). Full integration and real systemd behavior require a Linux host with Flask and a user systemd session. Review `git diff` and stage only source, tests, scripts and docs. Never commit instance data or output logs. To remove the demo service, run `systemctl --user stop sentinel-lab-demo.service`, remove only `~/.config/systemd/user/sentinel-lab-demo.service`, and run `systemctl --user daemon-reload`.
