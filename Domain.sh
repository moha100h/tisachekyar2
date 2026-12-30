#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
fail(){ echo "STOP: $*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail 'Run as root'
site=/etc/nginx/sites-available/tisa
envfile=/etc/tisa/tisa.env
state=/etc/tisa/installed
for cmd in python3 certbot nginx curl systemctl flock; do command -v "$cmd" >/dev/null || fail "Missing: $cmd"; done
exec 9>/run/tisa-domain.lock; flock -n 9 || fail 'Already running'
[[ -f $site && /etc/nginx/sites-enabled/tisa -ef $site && -f $envfile && -f $state ]] || fail 'Standard Tisa installation not found'
read -rp 'Domain only (example.ir): ' d
d=${d,,}
[[ ${#d} -le 253 && $d =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+ir$ ]] || fail 'Invalid .ir domain'
ip=$(sed -nE 's|^BASE_URL="https://([0-9.]+)"$|\1|p' "$envfile")
[[ -n $ip && $(cat "$state") == "https://$ip" ]] || fail 'Expected a standard IP installation only'
python3 - "$d" "$ip" <<'PY'
import sys,socket,ipaddress
d,ip=sys.argv[1:];ipaddress.IPv4Address(ip)
a={r[4][0] for r in socket.getaddrinfo(d,80)}
if a!={ip}:sys.exit('Check DNS: expected only '+ip+', got '+str(a))
PY
nginx -t
units=(tisa tisa@backup tisa@alerts)
if systemctl is-active --quiet tisa@bot; then units+=(tisa@bot); fi
for u in "${units[@]}"; do systemctl is-active --quiet "$u" || fail "Check $u"; done
read -rp 'Email for certificate notices: ' email
[[ $email == *@*.* ]] || fail 'Invalid email'
read -rp 'Accept Let’s Encrypt terms (https://letsencrypt.org/repository/) and switch domain? Type YES: ' answer
[[ $answer == YES ]] || fail 'Cancelled'
b=$(mktemp -d /root/tisa-domain.XXXXXXXX)
echo "Configuration backup: $b"
cp -a "$site" "$envfile" "$state" "$b/"
python3 - "$b" "$ip" "$d" <<'PY'
import sys,pathlib
folder,ip,d=sys.argv[1:];b=pathlib.Path(folder);s=(b/'tisa').read_text()
old='server { listen 80; server_name '+ip+'; return 301 https://'+ip+'$request_uri; }'
if not s.startswith(old+'\n') or s.count('server_name '+ip+';')!=2 or 'proxy_set_header Host '+ip+';' not in s or '/etc/tisa/ip.crt;' not in s or '/etc/tisa/ip.key;' not in s:sys.exit('Nonstandard Nginx config; no changes made')
http='server { listen 80; server_name '+d+'; location ^~ /.well-known/acme-challenge/ { root /var/www/tisa-acme; } location / { return 301 https://'+d+'$request_uri; } }\n'
(b/'stage').write_text(http+s)
tls=s[len(old)+1:].replace('server_name '+ip+';','server_name '+d+';').replace('Host '+ip+';','Host '+d+';').replace('/etc/tisa/ip.crt;',f'/etc/letsencrypt/live/{d}/fullchain.pem;').replace('/etc/tisa/ip.key;',f'/etc/letsencrypt/live/{d}/privkey.pem;')
(b/'final').write_text(http+tls)
PY
restart=0
rollback(){
 rc=$?;trap - EXIT INT TERM; set +e
 echo 'Restoring Tisa configuration' >&2
 cp -a "$b/tisa" "$site";cp -a "$b/tisa.env" "$envfile";cp -a "$b/installed" "$state"
 nginx -t && systemctl reload nginx
 if ((restart));then systemctl restart "${units[@]}";fi
 exit "$rc"
}
trap rollback EXIT
trap 'exit 1' INT TERM
install -d -m755 /var/www/tisa-acme
cat "$b/stage" >"$site";nginx -t;systemctl reload nginx
certbot certonly --webroot -w /var/www/tisa-acme --non-interactive --agree-tos --email "$email" --keep-until-expiring --cert-name "$d" -d "$d"
install -d -m755 /etc/letsencrypt/renewal-hooks/deploy
printf '#!/bin/sh\nnginx -t && systemctl reload nginx\n' >/etc/letsencrypt/renewal-hooks/deploy/tisa-reload
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/tisa-reload
systemctl enable --now certbot.timer
cat "$b/final" >"$site";nginx -t
sed -i "s|^BASE_URL=.*|BASE_URL=\"https://$d\"|" "$envfile"
printf 'https://%s\n' "$d" >"$state"
restart=1
systemctl restart "${units[@]}";systemctl reload nginx
sleep 2
for u in "${units[@]}";do systemctl is-active --quiet "$u" || fail "Check $u";done
curl --noproxy '*' --resolve "$d:443:127.0.0.1" -fsS --retry 4 --max-time 12 "https://$d/login" -o /dev/null
trap - EXIT INT TERM
echo "OK: https://$d/login"
