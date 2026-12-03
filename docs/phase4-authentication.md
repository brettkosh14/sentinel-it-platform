# SENTINEL Phase 4 — Authentication and RBAC

Apply from the existing Phase 3B Git repository using `python /path/to/apply_phase4.py`.
Run `python -m unittest discover -s tests -v`. Create accounts using
`python -m flask --app run users add admin --role admin`. Passwords are prompted without echo.

## Authorization design

Employees create and view their own tickets. Staff (technician, analyst, admin) can view and update all tickets and view infrastructure monitoring and health. Existing and automatically generated tickets without an owner are staff-only. Roles are stored in SQLite and checked server-side on every protected request; unknown endpoints are denied by default. Public routes are login, static assets and the minimal health endpoint. All users are created by a trusted local operator through the CLI; in-app account administration and distinct analyst/administrator permissions are future work.

Passwords use Werkzeug's salted password hashing. Login and logout use CSRF checks; sessions are signed with a persistent private key in instance/session.key and expire after 30 minutes of inactivity. Five failed attempts for a username trigger a five-minute cooldown. This is basic account-based throttling, not comprehensive brute-force protection. Session cookies are HttpOnly and SameSite=Lax; Secure is not enabled because the current server uses local HTTP. The database migration adds nullable ownership without deleting tickets. The local CLI and timer remain trusted processes, not web users. Never expose this development server to the network. Keep instance/ out of Git.

## Verification

Nine additional tests cover anonymous requests, password storage, login failures and throttling, CSRF, employee restrictions, ticket isolation, staff access and logout. The previous tests now authenticate rather than bypassing authorization. Existing test fixtures use disposable databases. Run all tests and verify manually on localhost before committing. Do not commit any real database, session key, passwords or logs.

## Rollback

Commit the preceding phase first. To revert an uncommitted Phase 4 patch, inspect `git status` and restore only the affected tracked source files, then remove only the Phase 4 untracked source files. The database migration adds tables and a column; it is intentionally nondestructive and is not removed by a source rollback. Restore a pre-migration database backup only if needed; doing so discards changes since the backup.
