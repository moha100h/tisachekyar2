#!/bin/bash
set -Eeuo pipefail
umask 077
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
stop(){ echo "STOP: $*" >&2; exit 1; }
[[ $EUID == 0 ]] || stop 'Run as root'
site=/etc/nginx/sites-available/tisa
envfile=/etc/tisa/tisa.env
state=/etc/tisa/installed
[[ -f $site && -f $envfile && -f $state ]] || stop 'Tisa installation files missing'
read -rp 'Domain (example.ir): ' d
d=${d,,}; d=${d#https://}; d=${d%/}
[[ ${#d} -le 253 && $d =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+ir$ ]] || stop 'Invalid .ir domain'
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
base=$(sed -nE 's|^BASE_URL="https://([a-zA-Z0-9.-]+)"$|\1|p' "$envfile")
marker=$(sed -nE 's|^https://([a-zA-Z0-9.-]+)$|\1|p' "$state")
probe(){
 local label=$1 url=$2 pattern=$3 code; shift 3
 code=$(curl -q --noproxy '*' --connect-timeout 4 --max-time 10 -sS -o "$tmp/body" -w '%{http_code}' "$@" "$url") || { echo "$label: connection/TLS failed"; return 1; }
 if [[ $code == 200 && -s $tmp/body ]] && grep -Fq -- "$pattern" "$tmp/body";then echo "$label: 200 OK";return 0;fi
 echo "$label: HTTP $code (unexpected response)";return 1
}
localtest(){ probe "HTTPS local $1" "https://$d/$1" "$2" --resolve "$d:443:127.0.0.1"; }
backend(){ probe 'Tisa web' http://127.0.0.1:8724/login 'ورود به حساب' -H "Host: $d" -H 'X-Forwarded-Proto: https'; }
echo '--- TISA diagnostics ---'
echo "domain=$d base=$base installed=$marker"
timeout 10 getent ahosts "$d" | awk '{print "DNS: "$1}' | sort -u || echo 'DNS lookup failed'
for u in nginx tisa tisa@backup tisa@alerts certbot.timer;do printf '%s: ' "$u";systemctl is-active "$u" || :;done
if [[ /etc/nginx/sites-enabled/tisa -ef $site ]]; then echo 'site enabled';else echo 'site NOT enabled';fi
grep -Eo 'server_name [A-Za-z0-9.-]+;' "$site" || :
nginx -t || :
cert=/etc/letsencrypt/live/$d/fullchain.pem
if [[ -s $cert ]];then openssl x509 -in "$cert" -noout -dates -checkhost "$d" || :;else echo 'No standard domain certificate';fi
backend || :
healthy=yes
localtest login 'ورود به حساب' || healthy=no
if [[ $healthy == yes ]]; then
 localtest static/style.css '{' || healthy=no
 localtest static/app.js '' || healthy=no
fi
probe 'Domain from VPS' "https://$d/login" 'ورود به حساب' || :
echo '--- End diagnostics ---'
if [[ $healthy == yes && $base == "$d" && $marker == "$d" ]];then echo 'Local domain works. Check external DNS, firewall, proxy and exact browser URL. No change.';exit 0;fi
[[ ${1:-} == --repair ]] || { echo 'Report only. No configuration changes.';exit 0; }
exec 9>/run/tisa-domain.lock;flock -n 9 || stop 'Already running'
[[ -n $base && $marker == "$base" && $(cat "$state") == "https://$base" && $(grep -c '^BASE_URL=' "$envfile") == 1 ]] || stop 'Inconsistent install state; manual review required'
[[ /etc/nginx/sites-enabled/tisa -ef $site && ! -L $site && ! -L $envfile && ! -L $state ]] || stop 'Nonstandard installation'
for cmd in certbot openssl nginx;do command -v "$cmd" >/dev/null || stop "Missing $cmd";done
nginx -t; systemctl is-active --quiet nginx || stop 'Nginx inactive'
backend || stop 'Check tisa.service first'
ip=$base
if [[ $base == "$d" ]];then read -rp 'Public IPv4 of VPS: ' ip;fi
python3 - "$d" "$ip" "$base" "$site" "$tmp" <<'PY'
import sys,ipaddress,socket,pathlib
d,ip,base,site,out=sys.argv[1:];p=pathlib.Path(out)
if not (base==d or base==ip):sys.exit('Wrong domain')
try:ipaddress.IPv4Address(ip)
except ValueError:sys.exit('Expected original IP or current domain only')
a={x[4][0] for x in socket.getaddrinfo(d,80)}
if a!={ip}:sys.exit('Expected DNS only, one A and no AAAA: '+str(a))
s=pathlib.Path(site).read_text()
def http(h):return 'server { listen 80; server_name '+h+'; location ^~ /.well-known/acme-challenge/ { root /var/www/tisa-acme; } location / { return 301 https://'+h+'$request_uri; } }\n'
def tls(h,c,k):return '''server {
 listen 443 ssl;
 server_name %s;
 ssl_certificate %s;
 ssl_certificate_key %s;
 client_max_body_size 512m;
 access_log off;
 location / {
  proxy_set_header Host %s;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_set_header X-Forwarded-Proto https;
  proxy_read_timeout 310s;
  proxy_pass http://127.0.0.1:8724;
 }
}
'''%(h,c,k,h)
old='server { listen 80; server_name '+ip+'; return 301 https://'+ip+'$request_uri; }\n'+tls(ip,'/etc/tisa/ip.crt','/etc/tisa/ip.key')
live='/etc/letsencrypt/live/'+d+'/'
final=http(d)+tls(d,live+'fullchain.pem',live+'privkey.pem')
if s.split()!=(old if base==ip else final).split():sys.exit('Custom or mixed site configuration. No changes.')
(p/'stage').write_text(http(d)+old if base==ip else s);(p/'final').write_text(final)
PY
read -rp 'Certificate email: ' email
[[ $email == *@*.* ]] || stop 'Invalid email'
read -rp 'Accept https://letsencrypt.org/repository/ and apply changes? YES: ' ans
[[ $ans == YES ]] || stop 'Cancelled'
b=$(mktemp -d /root/tisa-domain.XXXXXXXX);echo "Backup: $b"
cp -a "$site" "$envfile" "$state" "$b/"
units=(tisa);for u in tisa@backup tisa@alerts tisa@bot;do if systemctl is-active --quiet "$u";then units+=("$u");fi;done
restart=0
rollback(){
 trap - EXIT INT TERM;set +e
 echo 'Restoring previous site and Tisa settings';cp -a "$b/tisa" "$site";cp -a "$b/tisa.env" "$envfile";cp -a "$b/installed" "$state"
 nginx -t && systemctl reload nginx || echo 'CHECK nginx manually'
 if ((restart));then systemctl restart "${units[@]}" || echo 'CHECK services manually';fi
 rm -rf -- "$tmp";exit 1
}
trap rollback EXIT;trap 'exit 1' INT TERM
root=/var/www/tisa-acme
install -d -m755 "$root" "$root/.well-known" "$root/.well-known/acme-challenge"
cat "$tmp/stage" >"$site";nginx -t;systemctl reload nginx
sleep 1
challenge=$(mktemp "$root/.well-known/acme-challenge/tisa.XXXXXXXX");tag=${challenge##*/};echo "$tag" >"$challenge";chmod 644 "$challenge"
if ! probe 'ACME local' "http://$d/.well-known/acme-challenge/$tag" "$tag" --resolve "$d:80:127.0.0.1";then rm -f "$challenge";stop 'Check nginx ACME location';fi
rm -f "$challenge"
umask 022
certbot certonly --webroot -w "$root" --non-interactive --agree-tos --email "$email" --keep-until-expiring --cert-name "$d" -d "$d"
umask 077
cat "$tmp/final" >"$site";nginx -t
if [[ $base != "$d" ]];then
 sed -i "s|^BASE_URL=.*|BASE_URL=\"https://$d\"|" "$envfile";printf 'https://%s\n' "$d" >"$state"
 restart=1;systemctl restart "${units[@]}"
fi
systemctl reload nginx
ok=no
for i in {1..15};do sleep 1;if localtest login 'ورود به حساب';then ok=yes;break;fi;done
[[ $ok == yes ]] || stop 'Login failed'
localtest static/style.css '{';localtest static/app.js ''
for u in "${units[@]}";do systemctl is-active --quiet "$u" || stop "Check $u";done
install -d -m755 /etc/letsencrypt/renewal-hooks/deploy
hook=/etc/letsencrypt/renewal-hooks/deploy/tisa-reload
if [[ ! -e $hook ]];then printf '#!/bin/sh\nnginx -t && systemctl reload nginx\n' >"$hook";chmod 755 "$hook";fi
trap - INT TERM;trap 'rm -rf -- "$tmp"' EXIT
systemctl enable --now certbot.timer || echo 'WARNING: check certificate renewal timer'
echo "Local HTTPS verified: https://$d/login"
probe 'Domain from VPS' "https://$d/login" 'ورود به حساب' || echo 'Check external routing separately'
