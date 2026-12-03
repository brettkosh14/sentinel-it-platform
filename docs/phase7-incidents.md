# Phase 7 — Incident response management

Requires a clean, committed Phase 6 checkout. Stop the Flask server and user health timer before upgrading; back up instance/sentinel.db using SQLite's backup API or a copy while all writers are stopped. Run apply_phase7.py from the repository root, then run the full unit test suite. Starting the application migrates the existing incidents table by adding an assignee column and creates an incident timeline table. No incident rows are deleted. Keep the database and credentials out of Git. The app remains localhost-only.

## Design

- Analysts and administrators can open or manage investigations. All new routes use the existing default-deny endpoint policy; all state-changing requests verify the existing CSRF token.
- Existing SOC escalation creates an incident and links its original event. The case page exposes that event and its collected evidence without editing it. Creation and escalation timestamps are stored in existing records; new notes, assignment changes, severity changes and state transitions are stored as timeline entries.
- Cases progress Open → Investigating → Contained → Recovered → Closed. Closed cases may be reopened with a reason. Each transition requires a written reason. Case status is a documentation action, not proof of containment or an automated system change.
- Assignees must be existing administrator or analyst accounts. Assignment indicates responsibility, not exclusive access. Both roles can manage all incidents in this lab.
- Plain text reports include original observations and subsequent timeline entries. Treat reports as sensitive; redact before sharing. Timeline entries are append-only through the application, not tamper-proof against database administrators.

## Lab demonstration

Escalate a harmless file-change alert from the SOC, then visit /incidents. Assign an analyst, document the two hashes and the known test-file change, advance through the lifecycle with reasons, and download the report. Do not present a controlled exercise as a real compromise.

## Validation

Eight new tests cover anonymous access, employee and technician restrictions, incident creation and viewing, validation and CSRF, analyst assignment and notes, lifecycle constraints, and SOC-linked evidence/report generation. Run python -m unittest discover -s tests -v. Expected total: 52 if the earlier 44 tests are installed. Full integration validation must be done in the user's environment.
