# Phase 11 — Unified interface

Install from the clean Phase 10 repository using `python ~/Downloads/sentinel_phase11/apply_phase11.py`. Run `python -m unittest discover -s tests -v` before committing. This upgrade changes templates, static assets, tests and docs only; it does not modify authentication, routes, databases or background jobs.

## Features
- Shared responsive sidebar with role-aware navigation and active page indicator.
- Search modules using the sidebar field or `/`, filter displayed tickets, and toggle themes stored in browser local storage.
- Live dashboard resource graphs using the existing authenticated metrics API. Polling pauses while the page is hidden, and history is limited to 40 readings in memory.
- Attention center displays current ticket and incident counts, not background notifications.
- Profile menu and existing CSRF-protected sign-out; consistent forms, cards and tables across modules.

## Limitations
The frontend hides restricted links for usability; existing server-side authorization remains authoritative. Search is limited to module names and already loaded tickets. No cross-database search, new notification backend, or demo database is included. Prior standalone monitoring JS is preserved. No external fonts, JavaScript libraries or CDNs are needed. Light theme may retain a few inline accent colors from earlier modules.

## Rollback
Review changes with `git diff`. If you have not committed Phase 11, restore only the five tracked templates changed by this installer and remove only its four new files after reviewing them. If already committed, use a new revert commit for the Phase 11 commit. Do not delete `instance/` or reset database files. Keep the app bound to localhost.
