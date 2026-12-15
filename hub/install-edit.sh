#!/bin/sh
# Run as the same unprivileged user as od-cloud.service
set -eu
umask 077
: "${NAS_IP:?Set NAS_IP}"
case "$NAS_IP" in *[!0-9.]* ) exit 1;; esac
cd "$(dirname "$0")"
test "$(id -u)" != 0
test -s "$HOME/.config/od-hub/edit.key"
chmod 600 "$HOME/.config/od-hub/edit.key"
mountpoint -q "$HOME/od-cloud"
mkdir -p "$HOME/od-edit" "$HOME/.config/systemd/user"
if ! mountpoint -q "$HOME/od-edit"; then test -z "$(ls -A "$HOME/od-edit")"; fi
d="$HOME/.local/share/od-edit"
mkdir -p "$d"
curl -fsSL https://files.pythonhosted.org/packages/04/0b/4506cb2e831cea4b0214d3625430e921faaa05a7fb520458c75a2dbd2152/fusepy-3.0.1.tar.gz -o "$d/fuse.tar.gz"
echo "72ff783ec2f43de3ab394e3f7457605bf04c8cf288a2f4068b4cde141d4ee6bd  $d/fuse.tar.gz"|sha256sum -c -
tar -C "$d" -xzf "$d/fuse.tar.gz" --strip-components=1 fusepy-3.0.1/fuse.py
cp edit_mount.py "$d/"
PYTHONPATH="$d" /usr/bin/python3 -c 'import fuse'
cat >"$HOME/.config/systemd/user/od-edit.service" <<EOF
[Unit]
Description=OneDrive Hub durable on-demand editing
After=od-cloud.service
Requires=od-cloud.service
PartOf=od-cloud.service
[Service]
ExecStart=/usr/bin/python3 %h/.local/share/od-edit/edit_mount.py $NAS_IP %h/od-edit
ExecStop=-/usr/bin/fusermount -u %h/od-edit
Restart=on-failure
RestartSec=10
[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable od-edit.service
systemctl --user restart od-edit.service
sleep 2
mountpoint "$HOME/od-edit"
ls -A "$HOME/od-edit" >/dev/null
