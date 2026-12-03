#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/Development/sentinel-it-platform"
test -f scripts/lab_demo.py
test -x .venv/bin/python
mkdir -p "$HOME/.config/systemd/user"
unit="$HOME/.config/systemd/user/sentinel-lab-demo.service"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<'EOF'
[Unit]
Description=SENTINEL isolated loopback demo service
[Service]
Type=simple
WorkingDirectory=%h/Development/sentinel-it-platform
ExecStart=%h/Development/sentinel-it-platform/.venv/bin/python %h/Development/sentinel-it-platform/scripts/lab_demo.py
NoNewPrivileges=yes
EOF
if [[ -e "$unit" ]] && ! cmp -s "$tmp" "$unit"; then
    echo 'A different demo unit already exists; inspect it before continuing.' >&2
    exit 1
fi
install -m 644 "$tmp" "$unit"
systemctl --user daemon-reload
systemctl --user start sentinel-lab-demo.service
systemctl --user status sentinel-lab-demo.service --no-pager
