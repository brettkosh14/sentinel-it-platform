#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
unit=sentinel-web.service
if [[ ${1:-} == --remove ]]; then
    systemctl --user disable --now "$unit" || true
    # Remove only the unit installed by this script; keep any custom unit intact.
    dest="$HOME/.config/systemd/user/$unit"
    if [[ -f "$dest" ]] && cmp -s "$root/deploy/$unit" "$dest"; then
        rm -- "$dest"
        systemctl --user daemon-reload
    elif [[ -e "$dest" ]]; then
        echo "Custom unit retained at $dest; review it manually."
    fi
    exit 0
fi
[[ $# == 0 ]] || { echo 'Usage: bash scripts/install_web_service.sh [--remove]' >&2; exit 1; }
[[ "$root" == "$HOME/Development/sentinel-it-platform" ]] || { echo 'Expected repository at ~/Development/sentinel-it-platform.' >&2; exit 1; }
[[ -x "$root/.venv/bin/waitress-serve" ]] || { echo 'Install requirements-service.txt using the project virtual environment first.' >&2; exit 1; }
systemctl --user show-environment >/dev/null
if ! systemctl --user is-active --quiet "$unit"; then
    "$root/.venv/bin/python" - <<'PY'
import socket
with socket.socket() as s:
    s.settimeout(1)
    if s.connect_ex(('127.0.0.1', 5000)) == 0:
        raise SystemExit('Port 5000 is already occupied. Stop the existing Flask server with Ctrl+C first.')
PY
fi
dest="$HOME/.config/systemd/user/$unit"
mkdir -p -- "$(dirname -- "$dest")"
if [[ -e "$dest" ]] && ! cmp -s "$root/deploy/$unit" "$dest"; then
    echo "A different service file already exists at $dest; no changes made." >&2
    exit 1
fi
install -m 0644 "$root/deploy/$unit" "$dest"
systemctl --user daemon-reload
systemctl --user enable --now "$unit"
# Wait for the local HTTP health endpoint instead of trusting the initial process status.
"$root/.venv/bin/python" - <<'PY'
import json, time, urllib.request
for _ in range(20):
    try:
        with urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=2) as r:
            if json.load(r).get('status') == 'operational':
                print('SENTINEL is responding at http://127.0.0.1:5000')
                break
    except (OSError, ValueError):
        pass
    time.sleep(1)
else:
    raise SystemExit('Health check not ready. Run journalctl --user -u sentinel-web.service -n 30 --no-pager')
PY
