#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $EUID == 0 ]] || { echo 'Run as root'; exit 1; }
exec 9>/run/tisa-domain.lock
flock -n 9 || { echo 'Another domain operation is running'; exit 1; }
d=tisachek.ir
old=https://141.11.175.151
new=https://$d
e=/etc/tisa/tisa.env
s=/etc/tisa/installed
[[ -f $e && -f $s && ! -L $e && ! -L $s ]] || { echo 'Unexpected installation'; exit 1; }
nginx -t
systemctl is-active --quiet nginx
systemctl is-active --quiet tisa
check(){
 curl -q --noproxy '*' --resolve "$d:443:127.0.0.1" -sS --max-time 6 -o "$tmp/body" -w '%{http_code}' "$new/$1"
}
tmp=$(mktemp -d)
changed=0
units=(tisa)
for unit in tisa@alerts tisa@backup tisa@bot;do if systemctl is-active --quiet "$unit";then units+=("$unit");fi;done
finish(){
 rc=$?; trap - EXIT INT TERM HUP; set +e
 if ((changed)); then
  echo 'Check failed. Restoring previous files.'
  if cp -a "$b/tisa.env" "$e" && cp -a "$b/installed" "$s" && systemctl restart "${units[@]}";then echo 'Previous files restored; restart requested.';else echo "MANUAL RECOVERY REQUIRED: $b";fi
 fi
 rm -rf -- "$tmp"; exit "$rc"
}
trap finish EXIT
trap 'exit 1' INT TERM HUP
verify(){
 local p code
 for p in login static/style.css static/app.js; do
  code=$(check "$p") || return 1
  echo "$p: HTTP $code"
  [[ $code == 200 && -s $tmp/body ]] || return 1
  if [[ $p == login ]]; then grep -Fq 'ورود به حساب' "$tmp/body" || return 1;fi
 done
}
if [[ $(cat "$s") == "$new" && $(grep '^BASE_URL=' "$e") == "BASE_URL=\"$new\"" ]];then echo 'Already configured';verify;exit 0;fi
[[ $(cat "$s") == "$old" && $(grep '^BASE_URL=' "$e") == "BASE_URL=\"$old\"" ]] || { echo 'Unexpected BASE_URL or marker. No changes.';exit 1; }
code=$(check login);echo "Before: HTTP $code"
[[ $code == 302 ]] || { echo 'Unexpected response. No changes.';exit 1; }
b=$(mktemp -d /root/tisa-url.XXXXXXXX);cp -a "$e" "$s" "$b/";echo "Private backup: $b"
changed=1
sed -i "s|^BASE_URL=.*|BASE_URL=\"$new\"|" "$e"
printf '%s\n' "$new" >"$s"
systemctl restart tisa
ok=0
for i in {1..12};do sleep 1;if verify;then ok=1;break;fi;done
((ok)) || exit 1
if ((${#units[@]}>1)); then systemctl restart "${units[@]:1}";fi
for u in "${units[@]}";do systemctl is-active --quiet "$u";done
changed=0
echo "Local HTTPS verified: $new/login"
