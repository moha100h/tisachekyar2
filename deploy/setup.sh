# Sourced from the self-extracting installer.
conf=/etc/nginx/sites-available/tisa
state=/etc/tisa
appdir=/opt/tisa
data=/var/lib/tisa
if [[ -f $state/installed ]]; then
 echo 'Tisa already installed. No changes made.'
 cat "$state/installed"
 exit 0
fi
if [[ ! -f $state/pending ]]; then
 for item in "$state" "$appdir" "$data" "$conf" /etc/nginx/sites-enabled/tisa /etc/systemd/system/tisa{,@}.service; do
  [[ ! -e $item && ! -L $item ]] || fail "Existing installation or conflicting path: $item. No overwrite."
 done
 if id tisa >/dev/null 2>&1 || getent group tisa >/dev/null; then fail 'Existing tisa user or group. Use a clean server.'; fi
 install -d -m 700 "$state"
 echo "$hash" > "$state/pending"
fi
[[ $(cat "$state/pending") == "$hash" ]] || fail 'Resume with the same installer file.'
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
echo '[1/6] Installing packages'
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends python3 python3-venv nginx certbot ca-certificates openssl curl tzdata libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fontconfig fonts-dejavu-core util-linux
if ! systemctl is-active --quiet tisa; then
 python3 -c 'import socket; socket.socket().bind(("127.0.0.1",8724))' || fail 'Port 8724 busy.'
fi
echo '[2/6] Preparing application and Python environment'
id tisa >/dev/null 2>&1 || useradd -r -d "$data" -s /usr/sbin/nologin -U tisa
install -d -m 700 -o tisa -g tisa "$data"
install -d -m 755 "$appdir"
cp -r core.py app.py worker.py restore_cli.py requirements.txt templates static deploy/preflight.py "$appdir/"
python3 -m venv "$appdir/venv"
py=$appdir/venv/bin/python
"$py" -m pip install --disable-pip-version-check --retries 4 --timeout 60 -q -r requirements.txt
"$py" -m pip check
echo '[3/6] Configuration'
IFS= read -rp 'Domain without https:// [Enter for IPv4]: ' domain
if [[ -n $domain ]]; then
 host=${domain,,}
 [[ ${#host} -le 253 && $host =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]] || fail 'Invalid domain'
 getent ahostsv4 "$host" >/dev/null || fail 'Create the DNS A record first.'
else
 ip=${TISA_IP:-$(hostname -I | awk '{print $1}')}
 IFS= read -rp "Server IPv4 [$ip]: " host
 host=${host:-$ip}
 python3 -c 'import ipaddress,sys; ipaddress.IPv4Address(sys.argv[1])' "$host"
fi
IFS= read -rsp 'Telegram bot token [Enter to skip]: ' BOT_TOKEN; echo
[[ -z $BOT_TOKEN || $BOT_TOKEN =~ ^[0-9]+:[a-zA-Z0-9_-]+$ ]] || fail 'Invalid bot token format'
IFS= read -rp 'SMTP host: ' SMTP_HOST
IFS= read -rp 'SMTP port [587 STARTTLS / 465 TLS]: ' SMTP_PORT; SMTP_PORT=${SMTP_PORT:-587}
[[ -n $SMTP_HOST && $SMTP_PORT =~ ^[0-9]{1,5}$ ]] && ((10#$SMTP_PORT>0 && 10#$SMTP_PORT<=65535)) || fail 'Invalid SMTP host or port'
IFS= read -rp 'SMTP user [blank for trusted relay]: ' SMTP_USER
SMTP_PASS=''
if [[ -n $SMTP_USER ]]; then IFS= read -rsp 'SMTP password: ' SMTP_PASS; echo; fi
IFS= read -rp 'Sender email [SMTP user]: ' SMTP_FROM; SMTP_FROM=${SMTP_FROM:-$SMTP_USER}
GOOGLE_ID= GOOGLE_SECRET=
if [[ -n $domain ]]; then
 echo "Redirect URI: https://$host/google/callback"
 IFS= read -rp 'Google OAuth client ID [Enter to skip]: ' GOOGLE_ID
 if [[ -n $GOOGLE_ID ]]; then IFS= read -rsp 'Google OAuth secret: ' GOOGLE_SECRET; echo; [[ -n $GOOGLE_SECRET ]] || fail 'Missing OAuth secret'; fi
fi
export BASE_URL="https://$host" SMTP_HOST SMTP_PORT SMTP_PASS SMTP_USER SMTP_FROM BOT_TOKEN GOOGLE_ID GOOGLE_SECRET
(cd "$appdir" && runuser -u tisa -- "$py" preflight.py)
if [[ ! -e $state/key ]]; then (umask 077; openssl rand -hex 48 >"$state/key.tmp"; mv "$state/key.tmp" "$state/key"); fi
TISA_SECRET=$(cat "$state/key"); [[ ${#TISA_SECRET} == 96 ]] || fail 'Check key file.'
export TISA_SECRET TISA_DATA=$data
python3 - <<'PY'
import os,pathlib
p=pathlib.Path('/etc/tisa/tisa.env.tmp');p.touch(mode=0o600);p.chmod(0o600)
with p.open('w') as f:
 for k in 'TISA_SECRET TISA_DATA BASE_URL SMTP_HOST SMTP_PORT SMTP_PASS SMTP_USER SMTP_FROM BOT_TOKEN GOOGLE_ID GOOGLE_SECRET'.split():
  v=os.environ[k].replace('\\','\\\\').replace('"','\\"');f.write(f'{k}="{v}"\n')
p.replace('/etc/tisa/tisa.env')
PY
bot=no; if [[ -n $BOT_TOKEN ]]; then bot=yes; fi
unset TISA_SECRET SMTP_PASS BOT_TOKEN GOOGLE_SECRET
echo '[4/6] Starting services'
install -m 644 deploy/unit /etc/systemd/system/tisa@.service
sed -e 's|^ExecStart=.*|ExecStart=/opt/tisa/venv/bin/gunicorn -w 2 --timeout 300 --bind 127.0.0.1:8724 app:app|' -e 's/Checkyar %i/Checkyar Web/' deploy/unit >/etc/systemd/system/tisa.service
systemctl daemon-reload
units=(tisa tisa@backup tisa@alerts)
if [[ $bot == yes ]]; then units+=(tisa@bot); else systemctl disable --now tisa@bot || true; fi
for unit in "${units[@]}"; do systemctl enable "$unit"; systemctl restart "$unit"; done
curl -fsS --noproxy '*' --max-time 10 --retry 8 --retry-connrefused -H "Host: $host" http://127.0.0.1:8724/login >"$work/login"
grep -q 'ورود به حساب' "$work/login"
echo '[5/6] HTTPS and Nginx'
apply_site(){
 if [[ -f $conf ]]; then cp "$conf" "$work/previous"; fi
 install -m 644 "$work/site" "$conf"
 ln -sfn "$conf" /etc/nginx/sites-enabled/tisa
 if ! nginx -t; then
  if [[ -f $work/previous ]]; then cp "$work/previous" "$conf"; else rm -f /etc/nginx/sites-enabled/tisa "$conf"; fi
  fail 'Invalid Nginx configuration'
 fi
 systemctl enable --now nginx
 systemctl reload nginx
}
tls=()
if [[ -n $domain ]]; then
 install -d -m 755 /var/www/tisa-acme
 cat >site <<EOF
server {
 listen 80;
 server_name $host;
 location ^~ /.well-known/acme-challenge/ { root /var/www/tisa-acme; }
 location / { return 301 https://$host\$request_uri; }
}
EOF
 apply_site
 certbot certonly --webroot -w /var/www/tisa-acme --non-interactive --agree-tos --email "$SMTP_FROM" --keep-until-expiring --cert-name "$host" -d "$host"
 cert=/etc/letsencrypt/live/$host/fullchain.pem
 key=/etc/letsencrypt/live/$host/privkey.pem
 install -d /etc/letsencrypt/renewal-hooks/deploy
 printf '#!/bin/sh\nnginx -t && systemctl reload nginx\n' >/etc/letsencrypt/renewal-hooks/deploy/tisa-reload
 chmod 755 /etc/letsencrypt/renewal-hooks/deploy/tisa-reload
 systemctl enable --now certbot.timer
else
 cert=$state/ip.crt; key=$state/ip.key
 openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout "$key" -out "$cert" -subj "/CN=$host" -addext "subjectAltName=IP:$host" 2>openssl.log || { cat openssl.log; exit 1; }
 chmod 600 "$key"
 openssl x509 -in "$cert" -noout -fingerprint -sha256
 tls=(--cacert "$cert")
 echo "server { listen 80; server_name $host; return 301 https://$host\$request_uri; }" >site
fi
cat >>site <<EOF
server {
 listen 443 ssl;
 server_name $host;
 ssl_certificate $cert;
 ssl_certificate_key $key;
 client_max_body_size 512m;
 access_log off;
 location / {
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP \$remote_addr;
  proxy_set_header X-Forwarded-Proto https;
  proxy_read_timeout 310s;
  proxy_pass http://127.0.0.1:8724;
 }
}
EOF
apply_site
echo '[6/6] Checking HTTPS, assets and each service'
sleep 2
for unit in "${units[@]}" nginx; do systemctl is-active --quiet "$unit" || fail "Service failed: $unit"; done
for path in login static/app.js static/style.css; do
 curl --noproxy '*' --resolve "$host:443:127.0.0.1" "${tls[@]}" -fsS --max-time 15 "$BASE_URL/$path" >response
 [[ -s response ]] || fail 'Empty response'
 if [[ $path == login ]]; then grep -q 'ورود به حساب' response; fi
done
echo "$BASE_URL" >"$state/installed"
rm -f "$state/pending"
echo "TISA CHECKYAR: $BASE_URL"
