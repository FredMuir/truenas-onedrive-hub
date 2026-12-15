#!/bin/sh
# Run as normal Ubuntu user. Requires sudo, this script and odhub.crt in one directory.
set -eu
: "${NAS_IP:?Set NAS_IP}" "${NFS_PATH:?Set NFS_PATH}"
cd "$(dirname "$0")"
test "$(id -u)" != 0 || { echo "请用普通用户运行"; exit 1; }
test -s odhub.crt || { echo "缺少 odhub.crt"; exit 1; }
case "$NAS_IP" in *[!0-9.]* ) exit 1;; esac
case "$NFS_PATH" in *[!a-zA-Z0-9_./-]*|*/../*) exit 1;; /mnt/*/live) ;; *) exit 1;; esac
for f in "$HOME/.config/od-hub" "$HOME/.config/systemd/user/od-cloud.service" "$HOME/od-cloud"; do
 if [ -e "$f" ] || [ -L "$f" ]; then echo "已存在 $f，请手动核查"; exit 1; fi
done
if mountpoint -q /mnt/od-live; then echo "已有挂载，请手动核查"; exit 1; fi
sudo apt-get update
sudo apt-get install -y nfs-common rclone fuse3
dest=/mnt/od-live
sudo mkdir -p "$dest"
if ! mountpoint -q "$dest" && [ -n "$(ls -A "$dest")" ]; then echo "挂载点非空"; exit 1; fi
line="$NAS_IP:$NFS_PATH /mnt/od-live nfs rw,hard,_netdev,nofail,x-systemd.automount 0 0"
if ! grep -Fxq "$line" /etc/fstab; then
 if grep -Eq '[[:space:]]/mnt/od-live[[:space:]]' /etc/fstab; then echo "挂载点已经配置，请先核对"; exit 1; fi
 printf '\n%s\n' "$line" | sudo tee -a /etc/fstab >/dev/null
fi
sudo systemctl daemon-reload
mountpoint -q "$dest" || sudo systemctl start "$(systemd-escape -p --suffix=automount "$dest")"
ls -A "$dest" >/dev/null
findmnt -T "$dest"
mkdir -p "$HOME/od-cloud" "$HOME/.config/od-hub" "$HOME/.config/systemd/user"
test -z "$(ls -A "$HOME/od-cloud")" || { echo "云端挂载目录非空"; exit 1; }
umask 077
cp odhub.crt "$HOME/.config/od-hub/odhub.crt"
echo '请输入 odread 的 WebDAV 密码'
pw=$(systemd-ask-password 'odread password' | tr -d '\n' | rclone obscure -)
printf '[nasdav]\ntype = webdav\nvendor = other\nurl = https://%s:18443/\nuser = odread\npass = %s\n' "$NAS_IP" "$pw" > "$HOME/.config/od-hub/rclone.conf"
unset pw
rclone lsd nasdav: --ca-cert "$HOME/.config/od-hub/odhub.crt" --config "$HOME/.config/od-hub/rclone.conf" >/dev/null
cat > "$HOME/.config/systemd/user/od-cloud.service" <<'EOF'
[Unit]
Description=Read-only OneDrive via TrueNAS
[Service]
ExecStart=/usr/bin/rclone mount nasdav: %h/od-cloud --config %h/.config/od-hub/rclone.conf --ca-cert %h/.config/od-hub/odhub.crt --read-only --vfs-cache-mode off --buffer-size 8M
Restart=on-failure
RestartSec=20
[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now od-cloud.service
