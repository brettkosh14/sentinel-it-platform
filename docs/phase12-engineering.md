# Phase 12 — Engineering and local deployment

## CI checks

The workflow `.github/workflows/ci.yml` runs on pushes to main, PRs targeting main, and manual dispatch. It uses Python 3.12 and read-only repository permissions. Check GitHub's Actions tab or run `gh run list --workflow ci.yml --limit 5`. A private repository can use the account's included Actions allowance; usage beyond the allowance may incur charges if billing is enabled. No deployment occurs in CI.

The tests job installs application and optional deployment dependencies, checks dependency consistency, compiles source, checks undefined names/exports with Ruff and runs unittest discovery. The separate audit job resolves requirements and checks public vulnerability advisories via pip-audit. An audit failure may mean a known vulnerability, inaccessible index or a resolution error; inspect the log before changing requirements. Do not ignore or automatically fix advisories without reviewing compatibility and rerunning tests. CI tools and optional server dependencies are version-ranged or unpinned, and workflow action major tags can move. A green run is not proof that the app is secure.

## Local startup

After stopping `python run.py`, install optional WSGI requirements and the user unit:

```bash
cd ~/Development/sentinel-it-platform
source .venv/bin/activate
python -m pip install -r requirements-service.txt
bash scripts/install_web_service.sh
```

The unit starts at user login, binds only 127.0.0.1:5000 and restarts on failure. It does not enable user lingering, require root, alter system services, or change the health/backup timers. Close your terminal and use the browser normally. It does not run while the laptop is off; unless your user manager persists, it stops at logout.

```bash
systemctl --user status sentinel-web.service --no-pager
journalctl --user -u sentinel-web.service -n 30 --no-pager
curl --fail http://127.0.0.1:5000/api/health
systemctl --user restart sentinel-web.service
```

Before modifying source or running a development server:

```bash
systemctl --user stop sentinel-web.service
```

After changes and tests, use `systemctl --user start sentinel-web.service` to restart. Remove automatic startup with `bash scripts/install_web_service.sh --remove`. It retains your database and repository. Do not start the manual server and service on the same port.

## Before making the repository public

Review all commits and tracked files for credentials, personal logs, database snapshots, screenshots and email metadata. Review dependency findings. Add a license only after confirming the intended permissions and all third-party rights. Capture screenshots using fictional assets and accounts; never publish actual login details or host/network identifiers. Run the lab recovery and SOC drills and document real observed results, including limitations and AI assistance.
