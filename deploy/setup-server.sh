#!/usr/bin/env bash
# Sets up «رادار یزد پایدار» on its own server (Ubuntu or Debian), as a static site at https://paydar.ccima.trade.
# Run as root on the server, from the YazdPaydar folder copied there:
#   scp -r YazdPaydar root@185.252.86.226:/tmp/
#   ssh root@185.252.86.226 "bash /tmp/YazdPaydar/deploy/setup-server.sh"
# Running it again updates the files and keeps the certificate. DOMAIN and EMAIL can be set in the environment.
set -euo pipefail

DOMAIN="${DOMAIN:-paydar.ccima.trade}"
EMAIL="${EMAIL:-}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WEB=/var/www/yazd-paydar

[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo bash $0)."; exit 1; }
[ -f "$HERE/web/index.html" ] && [ -f "$HERE/web/data.json" ] || { echo "Missing $HERE/web/index.html or data.json."; exit 1; }

echo "== packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx certbot python3-certbot-nginx >/dev/null

echo "== files -> $WEB"
mkdir -p "$WEB"
cp -r "$HERE/web/." "$WEB/"
chown -R root:root "$WEB"
find "$WEB" -type d -exec chmod 755 {} +
find "$WEB" -type f -exec chmod 644 {} +

echo "== nginx site $DOMAIN"
cat > /etc/nginx/sites-available/yazd-paydar <<NGINX
# «رادار یزد پایدار»: static files only (YazdPaydar/deploy/setup-server.sh).
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;
    root $WEB;
    index index.html;
    charset utf-8;
    charset_types text/html text/plain text/css application/javascript application/json image/svg+xml;
    server_tokens off;

    gzip on;
    gzip_types application/json text/css application/javascript text/plain image/svg+xml;
    gzip_min_length 1024;
    gzip_vary on;

    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;

    location = /data.json { add_header Cache-Control "public, max-age=600" always; add_header X-Content-Type-Options nosniff always; }
    location ^~ /fonts/   { add_header Cache-Control "public, max-age=2592000" always; add_header X-Content-Type-Options nosniff always; }
    location / {
        try_files \$uri \$uri/ =404;
        add_header Cache-Control "public, max-age=300" always;
        add_header X-Content-Type-Options nosniff always;
    }
    # Hidden files (.git, .env) never go out.
    location ~ /\. { return 404; }
}
NGINX
ln -sf /etc/nginx/sites-available/yazd-paydar /etc/nginx/sites-enabled/yazd-paydar
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx >/dev/null
systemctl reload nginx

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  echo "== firewall: opening 80 and 443"
  ufw allow 'Nginx Full' >/dev/null
fi

echo "== HTTPS certificate (Let's Encrypt)"
if [ -n "$EMAIL" ]; then ACCOUNT=(--email "$EMAIL"); else ACCOUNT=(--register-unsafely-without-email); fi
if certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos "${ACCOUNT[@]}" --redirect --keep-until-expiring; then
  echo "Ready: https://$DOMAIN/"
else
  echo "The certificate was not issued (DNS not yet pointing here, port 80 closed, or Let's Encrypt unreachable)."
  echo "The site works over plain HTTP for now: http://$DOMAIN/  Run this script again to retry."
fi
