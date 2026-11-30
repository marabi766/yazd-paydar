#!/usr/bin/env bash
# Hardens the «رادار یزد پایدار» server (Ubuntu or Debian), in two steps so nobody is locked out.
#
# Step 1, with your NEW public key (make it in Termius: Keychain → + → Generate Key, then copy its public key):
#   curl -fsSL https://raw.githubusercontent.com/marabi766/yazd-paydar/main/deploy/harden.sh | bash -s -- "ssh-ed25519 AAAA… name"
#   - adds the new key; turns off password logins (keys only); firewall: only SSH, 80 and 443;
#     fail2ban bans an address after 5 failed SSH logins; security updates install themselves.
#   - the old key keeps working, so you can test the new one first.
# Step 2, after you have logged in with the NEW key in a new session:
#   curl -fsSL https://raw.githubusercontent.com/marabi766/yazd-paydar/main/deploy/harden.sh | bash -s -- --remove-old
#   - removes the key that was shared in the chat (only if another key is left).
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Run as root."; exit 1; }
AUTH=/root/.ssh/authorized_keys
# The public half of the key that was shared in the chat (a public key is not secret; this only finds it).
OLD_KEY_TAIL="QOQCBFpHQPx3iFVVIpkn52tu7"

if [ "${1:-}" = "--remove-old" ]; then
  [ -f "$AUTH" ] || { echo "No $AUTH."; exit 1; }
  others=$(grep -v "$OLD_KEY_TAIL" "$AUTH" | grep -cE '^(ssh-|ecdsa-|sk-)' || true)
  if ! grep -q "$OLD_KEY_TAIL" "$AUTH"; then echo "The old key is already gone."; exit 0; fi
  if [ "$others" -lt 1 ]; then echo "No other key in $AUTH: run step 1 with a new key first. Nothing changed."; exit 1; fi
  cp "$AUTH" "$AUTH.bak-$(date +%Y%m%d%H%M%S)"
  grep -v "$OLD_KEY_TAIL" "$AUTH" > "$AUTH.new" && mv "$AUTH.new" "$AUTH" && chmod 600 "$AUTH"
  echo "Old key removed. Keys left: $others. A backup of the previous file is next to it."
  exit 0
fi

NEW_KEY="${1:-}"
if [ -z "$NEW_KEY" ] || ! printf '%s' "$NEW_KEY" | grep -qE '^(ssh-(ed25519|rsa)|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh.com) [A-Za-z0-9+/=]{40,}'; then
  echo 'Give your NEW public key in quotes, e.g.  bash -s -- "ssh-ed25519 AAAA… phone"'; exit 1
fi
if printf '%s' "$NEW_KEY" | grep -q "$OLD_KEY_TAIL"; then echo "That is the old key. Make a new one."; exit 1; fi

echo "== new key"
install -d -m 700 /root/.ssh
touch "$AUTH" && chmod 600 "$AUTH"
if [ -s "$AUTH" ] && [ -n "$(tail -c1 "$AUTH")" ]; then echo >> "$AUTH"; fi   # end the last line first
grep -qF "$NEW_KEY" "$AUTH" || printf '%s\n' "$NEW_KEY" >> "$AUTH"

echo "== packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ufw fail2ban unattended-upgrades >/dev/null

echo "== SSH: keys only"
cat > /etc/ssh/sshd_config.d/90-yazd-paydar.conf <<'CONF'
# Set by YazdPaydar/deploy/harden.sh: log in with a key only.
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
MaxAuthTries 4
CONF
sshd -t
systemctl reload ssh 2>/dev/null || systemctl reload sshd

echo "== firewall: SSH, 80, 443"
PORTS=$(sshd -T 2>/dev/null | awk '$1=="port"{print $2}' | sort -u)
for p in ${PORTS:-22}; do ufw allow "$p/tcp" >/dev/null; done
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw --force enable >/dev/null

echo "== fail2ban for SSH"
cat > /etc/fail2ban/jail.d/yazd-paydar.local <<'CONF'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
CONF
systemctl enable --now fail2ban >/dev/null
systemctl restart fail2ban

echo "== automatic security updates"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
CONF

echo
echo "Done. Now open a NEW Termius session with the NEW key. If it works, run step 2 (--remove-old)."
echo "Firewall:"; ufw status | sed -n '1,12p'
