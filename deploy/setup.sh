# Sourced from the self-extracting installer.
conf=/etc/nginx/sites-available/tisa
state=/etc/tisa
appdir=/opt/tisa
data=/var/lib/tisa
source deploy/common.sh
if [[ ${1:-} == --domain ]];then source deploy/domain.sh;exit 0;fi
if [[ -f $state/installed ]]; then
 echo 'Tisa already installed. No changes made. Use update.sh or install.sh --domain for IP migration.'
 grep -Fxq "BASE_URL=\"$(cat "$state/installed")\"" "$state/tisa.env" || fail 'Stored address mismatch. Check BASE_URL.' 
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
answers=$state/answers
if [[ ${1:-} == --reset-input ]];then rm -f "$answers";fi
fields=(host domain BOT_TOKEN SMTP_HOST SMTP_PORT SMTP_USER SMTP_PASS SMTP_FROM GOOGLE_ID GOOGLE_SECRET)
if [[ -f $answers ]];then
 mapfile -d '' -t saved <"$answers"
 [[ ${#saved[@]} == ${#fields[@]} ]] || fail 'Incomplete saved settings. Run with --reset-input.'
 for i in "${!fields[@]}";do printf -v "${fields[i]}" '%s' "${saved[i]}";done
 unset saved
 echo "ادامه نصب: https://$host | برای اصلاح ورودی‌ها: bash install.sh --reset-input"
else
 echo 'چک‌یار تیسا | تنظیم اولیه • برای رد کردن گزینه‌های اختیاری Enter بزنید.'
 ask_domain
 if [[ -z $domain ]];then
  ip=${TISA_IP:-$(hostname -I | awk '{print $1}')}
  while :;do
   IFS= read -rp "IPv4 [$ip]: " host;host=${host:-$ip}
   if [[ $host =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] && (IFS=.;for octet in $host;do [[ $octet == 0 || $octet != 0* ]] && ((10#$octet<=255)) || exit 1;done);then break;fi
   echo 'Invalid IPv4' >&2
  done
  echo 'گواهی IP خودامضاست. بعداً برای دامنه از --domain استفاده کنید.'
 else
  dns_check
  echo 'قبل از ادامه: رکورد A به همین سرور، بدون AAAA نامعتبر، پورت‌های 80 و 443 باز باشند.'
  IFS= read -rp "https://$host | قبول شرایط https://letsencrypt.org/repository/ [yes]: " consent
  [[ ${consent,,} == yes ]] || fail 'Cancelled. Type yes to accept.'
 fi
 while :;do
  IFS= read -rsp 'توکن ربات تلگرام (اختیاری): ' BOT_TOKEN;echo
  [[ -z $BOT_TOKEN || $BOT_TOKEN =~ ^[0-9]+:[a-zA-Z0-9_-]+$ ]] && break
  echo 'Invalid Telegram token format' >&2
 done
 while :;do
  IFS= read -rp 'SMTP host: ' SMTP_HOST
  [[ $SMTP_HOST =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]] && break;echo 'Invalid SMTP host' >&2
 done
 while :;do
  IFS= read -rp 'SMTP port [587 STARTTLS / 465 TLS]: ' SMTP_PORT;SMTP_PORT=${SMTP_PORT:-587}
  if [[ $SMTP_PORT =~ ^[0-9]{1,5}$ ]] && ((10#$SMTP_PORT>0 && 10#$SMTP_PORT<=65535));then break;fi
  echo 'Invalid SMTP port' >&2
 done
 IFS= read -rp 'SMTP user [blank for trusted relay]: ' SMTP_USER
 SMTP_PASS=''
 if [[ -n $SMTP_USER ]];then IFS= read -rsp 'SMTP password: ' SMTP_PASS;echo;fi
 while :;do
  IFS= read -rp 'Sender email + SSL contact [SMTP user]: ' SMTP_FROM;SMTP_FROM=${SMTP_FROM:-$SMTP_USER}
  [[ $SMTP_FROM =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] && break;echo 'Invalid email' >&2
 done
 GOOGLE_ID= GOOGLE_SECRET=
 if [[ -n $domain ]];then
  echo "Google redirect URI: https://$host/google/callback"
  IFS= read -rp 'Google OAuth client ID (اختیاری): ' GOOGLE_ID
  if [[ -n $GOOGLE_ID ]];then until [[ -n $GOOGLE_SECRET ]];do IFS= read -rsp 'Google OAuth secret: ' GOOGLE_SECRET;echo;done;fi
 fi
 (umask 077;for field in "${fields[@]}";do printf '%s\0' "${!field}";done >"$answers.tmp";mv "$answers.tmp" "$answers")
fi
if [[ -n $domain ]];then dns_check;fi
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
echo '[1/6] Installing packages'
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng python3 python3-venv nginx certbot ca-certificates openssl curl tzdata libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fontconfig fonts-dejavu-core util-linux
if ! systemctl is-active --quiet tisa; then
 python3 -c 'import socket; socket.socket().bind(("127.0.0.1",8724))' || fail 'Port 8724 busy.'
fi
echo '[2/6] Preparing application and Python environment'
id tisa >/dev/null 2>&1 || useradd -r -d "$data" -s /usr/sbin/nologin -U tisa
install -d -m 700 -o tisa -g tisa "$data"
install -d -m 755 "$appdir"
cp -r core.py app.py worker.py restore_cli.py studio.py showcase.py content.py academy.py growth.py smart.py monitor.py requirements.txt templates static deploy/preflight.py "$appdir/"
python3 -m venv "$appdir/venv"
py=$appdir/venv/bin/python
"$py" -m pip install --disable-pip-version-check --retries 4 --timeout 60 -q -r requirements.txt
"$py" -m pip check
echo '[3/6] Testing settings'
export BASE_URL="https://$host" SMTP_HOST SMTP_PORT SMTP_PASS SMTP_USER SMTP_FROM BOT_TOKEN GOOGLE_ID GOOGLE_SECRET
(cd "$appdir" && runuser -u tisa -- "$py" preflight.py) || fail 'Check SMTP or bot settings. Run: bash install.sh --reset-input'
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
units=(tisa tisa@backup tisa@alerts tisa@monitor)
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
 http_block >site
 apply_site
 issue
else
 cert=$state/ip.crt; key=$state/ip.key
 openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout "$key" -out "$cert" -subj "/CN=$host" -addext "subjectAltName=IP:$host" 2>openssl.log || { cat openssl.log; exit 1; }
 chmod 600 "$key"
 openssl x509 -in "$cert" -noout -fingerprint -sha256
 tls=(--cacert "$cert")
 echo "server { listen 80; server_name $host; return 301 https://$host\$request_uri; }" >site
fi
tls_block >>site
apply_site
echo '[6/6] Checking HTTPS, assets and each service'
for unit in "${units[@]}" nginx; do systemctl is-active --quiet "$unit" || fail "Service failed: $unit"; done
ok=0
for attempt in {1..8};do sleep 1;if site_check;then ok=1;break;fi;done
((ok)) || fail 'HTTPS failed: verify BASE_URL, certificate and server_name. Retry with same installer.'
grep -Fxq "BASE_URL=\"$BASE_URL\"" "$state/tisa.env" || fail 'BASE_URL mismatch'
printf '%s\n' "$hash" >"$appdir/.release"
echo "$BASE_URL" >"$state/installed.tmp"
rm -f "$answers"
mv "$state/installed.tmp" "$state/installed"
rm -f "$state/pending"
echo "TISA CHECKYAR: $BASE_URL/login"
if [[ -n $domain ]];then public_check;fi
