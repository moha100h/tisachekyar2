#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "Installation stopped on line $LINENO. Check the error before retrying." >&2' ERR
cd "$(dirname "$(readlink -f "$0")")"
[[ $EUID -eq 0 ]] || { echo 'Run with sudo'; exit 1; }
[[ -f core.py && -f templates/base.html && -d /run/systemd/system ]] || { echo 'Extract the full package on a systemd host first.'; exit 1; }
source /etc/os-release
case "$ID:$VERSION_ID" in ubuntu:24.04|debian:12|debian:13) ;; *) echo 'Use Ubuntu 24.04 or Debian 12/13'; exit 1;; esac
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends python3 python3-venv nginx certbot python3-certbot-nginx ca-certificates openssl curl tzdata libpango-1.0-0 libpangoft2-1.0-0 fontconfig fonts-dejavu-core
read -rp 'Domain without scheme [blank = IPv4]: ' domain
if [[ -n "$domain" ]]; then
 [[ $domain =~ ^([a-zA-Z0-9][a-zA-Z0-9-]*\.)+[a-zA-Z]{2,63}$ ]] || exit 1
 host=${domain,,}
else
 host=${TISA_IP:-$(hostname -I | awk '{print $1}')}
 python3 -c 'import ipaddress,sys;ipaddress.IPv4Address(sys.argv[1])' "$host"
fi
read -rsp 'Telegram bot token (optional): ' BOT_TOKEN; echo
read -rp 'SMTP host: ' SMTP_HOST
read -rp 'SMTP port [587 STARTTLS, 465 TLS]: ' SMTP_PORT; SMTP_PORT=${SMTP_PORT:-587}
read -rp 'SMTP user: ' SMTP_USER
read -rsp 'SMTP password: ' SMTP_PASS; echo
read -rp 'Sender email [SMTP user]: ' SMTP_FROM; SMTP_FROM=${SMTP_FROM:-$SMTP_USER}
[[ -n $SMTP_HOST && $SMTP_FROM == *@* && $SMTP_PORT =~ ^[0-9]+$ ]] || { echo 'Invalid SMTP settings'; exit 1; }
GOOGLE_ID= GOOGLE_SECRET=
if [[ -n "$domain" ]]; then
 read -rp 'Google OAuth client ID (optional): ' GOOGLE_ID
 if [[ -n $GOOGLE_ID ]]; then read -rsp 'Google OAuth client secret: ' GOOGLE_SECRET;echo; [[ -n $GOOGLE_SECRET ]] || exit 1;fi
fi
id tisa >/dev/null 2>&1 || useradd -r -d /var/lib/tisa -s /usr/sbin/nologin -U tisa
install -d -m 700 -o tisa -g tisa /var/lib/tisa
install -d -m 755 /opt/tisa
install -d -m 700 /etc/tisa
if [[ ! -f /etc/tisa/key ]];then (umask 077; openssl rand -hex 48 > /etc/tisa/key);fi
TISA_SECRET=$(cat /etc/tisa/key)
[[ ${#TISA_SECRET} -ge 64 ]] || exit 1
export TISA_SECRET
export TISA_DATA=/var/lib/tisa BASE_URL="https://$host" SMTP_HOST SMTP_PORT SMTP_PASS SMTP_USER SMTP_FROM BOT_TOKEN GOOGLE_ID GOOGLE_SECRET
python3 - <<'PY'
import os,pathlib
p=pathlib.Path('/etc/tisa/tisa.env');p.touch(mode=0o600);p.chmod(0o600)
with p.open('w') as f:
 for k in 'TISA_SECRET TISA_DATA BASE_URL SMTP_HOST SMTP_PORT SMTP_PASS SMTP_USER SMTP_FROM BOT_TOKEN GOOGLE_ID GOOGLE_SECRET'.split():
  v=os.environ[k].replace('\\','\\\\').replace('"','\\"');f.write(f'{k}="{v}"\n')
PY
cp -r core.py app.py worker.py restore_cli.py requirements.txt templates static /opt/tisa/
cd /opt/tisa
chmod 755 static templates
chmod 644 *.py static/* templates/*
python3 -m venv venv
venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
venv/bin/python -c 'import app,worker'
cat >/etc/systemd/system/tisa@.service <<'UNIT'
[Unit]
Description=Tisa Checkyar %i
After=network-online.target
Wants=network-online.target
[Service]
User=tisa
Group=tisa
WorkingDirectory=/opt/tisa
EnvironmentFile=/etc/tisa/tisa.env
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=HOME=/var/lib/tisa
ExecStart=/opt/tisa/venv/bin/python worker.py %i
Restart=always
RestartSec=5
UMask=0077
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/tisa
ProtectHome=true
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
UNIT
sed -e 's/^ExecStart=.*/ExecStart=\/opt\/tisa\/venv\/bin\/gunicorn -w 2 --timeout 300 --bind 127.0.0.1:8724 app:app/' -e 's/Checkyar %i/Checkyar Web/' /etc/systemd/system/tisa@.service >/etc/systemd/system/tisa.service
systemctl daemon-reload
for unit in tisa tisa@backup tisa@alerts;do systemctl enable "$unit";systemctl restart "$unit";done
if [[ -n $BOT_TOKEN ]]; then systemctl enable tisa@bot;systemctl restart tisa@bot;else systemctl disable --now tisa@bot || true;fi
curl -fsS --retry 8 --retry-connrefused -H "Host: $host" http://127.0.0.1:8724/login >/dev/null
conf=/etc/nginx/sites-available/tisa
if [[ -z "$domain" ]];then
 if [[ ! -f /etc/tisa/ip.crt ]] || ! openssl x509 -checkip "$host" -noout -in /etc/tisa/ip.crt | grep -q 'does match';then
 openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout /etc/tisa/ip.key -out /etc/tisa/ip.crt -subj "/CN=$host" -addext "subjectAltName=IP:$host"
 fi
 cat >"$conf" <<EOF
server { listen 80; server_name $host; return 301 https://$host\$request_uri; }
server {
 listen 443 ssl;
 ssl_certificate /etc/tisa/ip.crt;
 ssl_certificate_key /etc/tisa/ip.key;
EOF
else
 printf 'server {\n listen 80;\n' >"$conf"
fi
cat >>"$conf" <<EOF
 server_name $host;
 client_max_body_size 512m;
 access_log off;
 location / {
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP \$remote_addr;
  proxy_set_header X-Forwarded-Proto \$scheme;
  proxy_read_timeout 310s;
  proxy_pass http://127.0.0.1:8724;
 }
}
EOF
ln -sfn "$conf" /etc/nginx/sites-enabled/tisa
nginx -t
systemctl enable --now nginx;systemctl reload nginx
if [[ -n "$domain" ]]; then
 certbot --nginx --non-interactive --agree-tos --email "$SMTP_FROM" --redirect --keep-until-expiring -d "$host"
 systemctl enable --now certbot.timer
else
 openssl x509 -in /etc/tisa/ip.crt -noout -fingerprint -sha256
fi
systemctl is-active tisa tisa@backup tisa@alerts nginx
echo "Tisa: https://$host"
