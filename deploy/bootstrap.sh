#!/usr/bin/env bash
# One command on a fresh Ubuntu or Debian server, as root:
#   curl -fsSL https://raw.githubusercontent.com/marabi766/yazd-paydar/main/deploy/bootstrap.sh | bash
# Clones the public repo of «رادار یزد پایدار» to /opt/yazd-paydar, sets up nginx and HTTPS (setup-server.sh), and
# installs a timer that pulls the repo every 5 minutes and copies a new version into the site. Running it again is safe.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/marabi766/yazd-paydar.git}"
BRANCH="${BRANCH:-main}"
DIR=/opt/yazd-paydar

[ "$(id -u)" -eq 0 ] || { echo "Run as root."; exit 1; }
export DEBIAN_FRONTEND=noninteractive
command -v git >/dev/null || { apt-get update -qq; apt-get install -y -qq git >/dev/null; }

if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q origin "$BRANCH" && git -C "$DIR" reset -q --hard "origin/$BRANCH"
else
  git clone -q --depth 1 --branch "$BRANCH" "$REPO_URL" "$DIR"
fi

bash "$DIR/deploy/setup-server.sh"

cat > /usr/local/sbin/yazd-paydar-update <<'SH'
#!/usr/bin/env bash
# Pull the public repo; copy web/ into the site only when the commit changed.
set -euo pipefail
DIR=/opt/yazd-paydar
before=$(git -C "$DIR" rev-parse HEAD)
git -C "$DIR" fetch -q --depth 1 origin "$(git -C "$DIR" rev-parse --abbrev-ref HEAD)"
git -C "$DIR" reset -q --hard FETCH_HEAD
after=$(git -C "$DIR" rev-parse HEAD)
if [ "$before" != "$after" ]; then
  cp -r "$DIR/web/." /var/www/yazd-paydar/
  find /var/www/yazd-paydar -type f -exec chmod 644 {} +
  echo "yazd-paydar: updated $before -> $after"
fi
SH
chmod 755 /usr/local/sbin/yazd-paydar-update

cat > /etc/systemd/system/yazd-paydar-update.service <<'UNIT'
[Unit]
Description=Pull «رادار یزد پایدار» from GitHub and update the site
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/yazd-paydar-update
UNIT
cat > /etc/systemd/system/yazd-paydar-update.timer <<'UNIT'
[Unit]
Description=Pull «رادار یزد پایدار» every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
RandomizedDelaySec=30s

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now yazd-paydar-update.timer >/dev/null
echo "Auto-update on: every 5 minutes from $REPO_URL ($BRANCH). Log: journalctl -u yazd-paydar-update"
