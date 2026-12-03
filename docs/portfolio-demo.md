# SENTINEL portfolio demonstration

This optional read-only showcase uses a fresh temporary copy of the application's source, its real templates, authentication and database schema, and explicitly fictional records. The normal local service on port 5000 is not modified. The showcase listens on loopback port 5001 by default. It does not import your actual database, credentials, backups, device inventory, or metrics.

From the repository root, activate the existing virtual environment and run:

```sh
python scripts/portfolio_demo.py --check
python scripts/portfolio_demo.py
```

The validation command initializes the database, checks the seeded counts and SQLite integrity, logs into the demo using its randomly generated password, renders the principal pages, and verifies that scan and remediation POST requests are rejected. The second command starts the demo and prints a temporary password. Open http://127.0.0.1:5001 and sign in as `demo-admin` with that password. Keep the terminal open; Ctrl+C exits the demo. A normal exit deletes the temporary directory; an abrupt termination can leave fictional files in `/tmp`.

The showcase includes 15 sample assets, 25 tickets, 12 SOC events, 5 investigations, 8 remediation jobs, 24 initial audit records, 48 health snapshots and two SQLite snapshots of the demo database. Metric values are simulated. No live scans, commands, or repairs are performed. All mutation forms are disabled except authentication, and the server rejects action POSTs. Reports can be viewed/downloaded for fictional investigations. Authentication and viewing audit records may append demonstration audit entries. To test real functionality, use the separate normal installation on port 5000 in an authorized lab. Keep both servers on localhost.

For a public portfolio, capture only the clearly labeled demo pages. Avoid displaying temporary passwords, browser autofill values, personal details, or real logs. A source and history review is still needed before publication. The demo does not constitute a penetration test or a production deployment.
