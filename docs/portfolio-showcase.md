# SENTINEL | Portfolio showcase

These screenshots were captured from the running SENTINEL portfolio demonstration on December 3, 2026. The demo contains fictional assets, tickets, incidents, audit entries and simulated telemetry. It is not evidence of real enterprise incidents or production deployment. The local lab application and demo are separate; see [demo instructions](portfolio-demo.md).

## Operations Center

![Operations dashboard with 15 fictional assets, 13 active tickets, four unclosed incidents and 12 resolved tickets](screenshots/overview.webp)

[Full dashboard and ticket list](screenshots/overview-full.webp). The overview above is a crop of the same screenshot.

## Demonstrated modules

### Simulated infrastructure telemetry

Simulated CPU, memory, disk, temperature and network readings. The normal local mode collects host metrics.

![Simulated infrastructure telemetry in the SENTINEL demo](screenshots/infrastructure.webp)

### Asset inventory

15 fictional asset records, including 12 active assets and three in maintenance.

![Asset inventory in the SENTINEL demo](screenshots/assets.webp)

### Security Operations Center

12 fictional security events across new, acknowledged and escalated states.

![Security Operations Center in the SENTINEL demo](screenshots/soc.webp)

### Incident investigation workspace

Example investigation with analyst assignment and a documented response lifecycle.

![Incident investigation workspace in the SENTINEL demo](screenshots/incident-detail.webp)

### Incident response queue

Five fictional investigations at different lifecycle stages.

![Incident response queue in the SENTINEL demo](screenshots/incidents.webp)

### Remediation request history

Illustrative maintenance history with simulated outcomes. The live lab uses restricted, approved actions.

![Remediation request history in the SENTINEL demo](screenshots/remediation.webp)

### Backup and Recovery Center

Two demo snapshots and a recovery workflow designed to avoid replacing the live database during drills.

![Backup and Recovery Center in the SENTINEL demo](screenshots/backups.webp)

### Administrative Audit Center

Example administrative event counters and filtering controls.

![Administrative Audit Center in the SENTINEL demo](screenshots/audit.webp)

## Reproduce the showcase

From a configured project environment, run:

```bash
python scripts/portfolio_demo.py --check
python scripts/portfolio_demo.py
```

Open `http://127.0.0.1:5001` and use the temporary login displayed locally. Do not share credentials or commit the real `instance/` directory. The demo is a read-only showcase; its controls are not evidence of live execution.

## Engineering evidence

See the repository's Actions tab for actual CI runs and the project README for architecture, installation and limitations. The implementation was AI-assisted; these screenshots document a working local installation, not an independent security audit.
