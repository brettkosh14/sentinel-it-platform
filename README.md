# SENTINEL

**Enterprise IT operations & cybersecurity lab**

[![SENTINEL CI](https://github.com/brettkosh14/sentinel-it-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/brettkosh14/sentinel-it-platform/actions/workflows/ci.yml)

SENTINEL is an independent, AI-assisted portfolio project that integrates service desk operations, Linux monitoring, asset inventory and security incident response in a single local Flask application. Its goal is to demonstrate practical IT administration, troubleshooting, secure application design and reproducible testing in an authorized lab. It is not a production SIEM or a replacement for enterprise security software.


## Portfolio showcase

![SENTINEL Operations Center](docs/screenshots/overview.webp)

SENTINEL includes an isolated portfolio demonstration
environment with fictional enterprise records and
simulated infrastructure readings.

[Explore the full application showcase](docs/portfolio-showcase.md)

[Launch the demonstration environment](docs/portfolio-demo.md)

## Capabilities

| Module | Implementation |
| --- | --- |
| Service desk | Create tickets, track priority and status, enforce employee ticket ownership. |
| Infrastructure | Live CPU, memory, disk and local network counters; periodic health checks. |
| Identity | Local accounts, hashed passwords, sessions, login throttling and role-based access. |
| Assets | Manual lab inventory, local hardware and Debian package inventory, maintenance records and ticket links. |
| SOC | Local file integrity baselines, application authentication events and listening TCP port observations. |
| Incidents | Assign investigations, examine linked evidence, record notes, manage lifecycle and export reports. |
| Remediation | Administrator-approved fixed actions and verified recovery of a dedicated test service. |
| Backups | SQLite snapshots, SHA-256 and database checks, isolated recovery drills and retention. |
| Audit | Searchable web action history, with secrets excluded. |
| Interface | Shared responsive layout, role-aware navigation, themes and live charts. |
| Engineering | Automated regression tests, targeted lint checks, dependency auditing and optional user-level WSGI service. |

## Architecture

```mermaid
flowchart TD
    B[Local browser] --> W[Flask / optional Waitress]
    W --> A[Authentication and authorization]
    A --> M[Service desk / assets / SOC / incidents / remediation]
    M --> D[(SQLite in instance directory)]
    W --> P[Local Linux metrics]
    T[User systemd timers] --> H[Health checks and backup CLI]
    H --> D
    D --> S[Local verified backup snapshots]
    M --> L[Approved isolated lab service]
```

See [Phase 12 engineering notes](docs/phase12-engineering.md) and the other files under `docs/` for implementation and lab procedures.

## Run locally (Ubuntu / Lubuntu, Python 3.12)

```bash
sudo apt install python3-venv python3-pip git
git clone https://github.com/brettkosh14/sentinel-it-platform.git
cd sentinel-it-platform
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app run users add admin --role admin
python run.py
```

Open `http://127.0.0.1:5000`. A private repository requires an authorized GitHub login. Create the administrator only on first use. Keep the application on localhost. Optional user accounts can be created with the `users add` CLI and roles `employee`, `technician` and `analyst`.

## Testing and CI

```bash
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the regression suite, Python compilation, targeted Ruff checks and a separate `pip-audit` scan on pushes to `main` and pull requests. It does not require access to a personal database or deployment credentials. The badge reflects actual workflow results when visible; private repository badges may require access.

## Optional local service

For an existing checkout at `~/Development/sentinel-it-platform`, stop the Flask development server and run:

```bash
python -m pip install -r requirements-service.txt
bash scripts/install_web_service.sh
systemctl --user status sentinel-web.service --no-pager
```

See [engineering notes](docs/phase12-engineering.md) for startup, troubleshooting and removal. This is a local WSGI deployment, not a publicly exposed production installation.

## Security and limitations

- Only use the application on your own machine or an explicitly authorized lab. No remote network scanning is performed.
- Local HTTP is loopback-only. Internet exposure, TLS and production hardening are outside the current scope.
- No arbitrary shell execution; remediation is confined to predefined operations.
- The detection engine is intentionally small and rule-based. Observations can have benign causes.
- Local backups are not encrypted or off-site. Audit records are not tamper-proof. Background job actions are not covered by all web audit hooks.
- The `instance/` directory contains private records, local session keys and backups; never publish it. Redact screenshots and reports before sharing.
- AI-assisted implementation must be reviewed, tested and understood before presenting the project as a work sample.

## Portfolio status

Local development and testing. Public release is pending a documentation, privacy, dependency and security review. Screenshots and reproducible lab reports should be added using sanitized demonstration data.
