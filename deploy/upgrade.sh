# Called from the self-contained update.sh only.
appdir=/opt/tisa
state=/etc/tisa
data=/var/lib/tisa
vault=/var/backups/tisa
conf=/etc/nginx/sites-available/tisa
[[ ! -e $state/pending ]] || fail 'Unfinished installation. Resume it first.'
for f in "$state/key" "$state/tisa.env" "$appdir/app.py" "$appdir/venv/bin/python" "$appdir/core.py" "$data/accounts.db" "$conf"; do
 [[ -s $f ]] || fail "Not a standard Tisa installation: $f missing. No changes."
done
[[ ! -L $appdir && ! -L $data && ! -L $state ]] || fail 'Custom paths not supported.'
grep -Fxq "TISA_DATA=\"$data\"" "$state/tisa.env" || fail 'Custom database path. No changes.'
grep -Fxq "TISA_SECRET=\"$(cat "$state/key")\"" "$state/tisa.env" || fail 'Key mismatch. No changes.'
url=$(sed -n 's/^BASE_URL="\(https:\/\/[A-Za-z0-9.-]*\)"$/\1/p' "$state/tisa.env")
[[ -n $url ]] || fail 'Check BASE_URL.'
host=${url#https://}
if [[ -e $state/installed && $(cat "$state/installed") != "$url" ]];then fail 'BASE_URL and installed differ. No changes.';fi
tls=()
if [[ $host =~ ^[0-9.]+$ ]];then tls=(--cacert "$state/ip.crt");fi
deps=0
if ! cmp -s requirements.txt "$appdir/requirements.txt"; then
 [[ $(sha256sum "$appdir/requirements.txt" | cut -d' ' -f1) == cbe61da5fb1a1c7fb4755b1aa351935d9c2677bcc1f2f8a0908726becf928d8c ]] || fail 'Unknown dependency set.'
 deps=1
fi
units=(tisa tisa@alerts tisa@backup)
if systemctl is-active --quiet tisa@bot; then units+=(tisa@bot); elif systemctl is-enabled --quiet tisa@bot; then fail 'Enabled bot is not running. Check it first.'; fi
for unit in nginx "${units[@]}"; do systemctl is-active --quiet "$unit" || fail "Service not running: $unit"; done
if [[ -f $appdir/.release ]] && [[ $(cat "$appdir/.release") == "$hash" ]]; then echo 'Already up to date: 4.1.2'; exit 0; fi
if ! command -v tesseract >/dev/null || ! tesseract --list-langs 2>/dev/null | grep -qx fas || ! tesseract --list-langs 2>/dev/null | grep -qx eng; then
 export DEBIAN_FRONTEND=noninteractive
 apt-get -o Acquire::Retries=3 update
 apt-get -o Acquire::Retries=3 install -y --no-install-recommends tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng
fi
if systemctl is-enabled --quiet tisa@monitor; then units+=(tisa@monitor); fi
umask 077
install -d -m 700 "$vault"
stamp=$(date -u +%Y%m%dT%H%M%SZ)-$$
snap=$vault/$stamp
mkdir "$snap"
appsize=$(du -sb "$appdir" | cut -f1)
dbsize=$(du -sb "$data" | cut -f1)
freebytes(){ df -PB1 "$1" | awk 'END{print $4}'; }
(( $(freebytes "$vault") > dbsize+2*appsize+134217728 && $(freebytes "$appdir") > appsize+67108864 )) || fail 'Insufficient free space for backup and staging.'
next=$appdir.next-$stamp
old=$appdir.old-$stamp
stopped=0
committed=0
recover(){
 rc=$?; trap - EXIT; set +e
 if (( ! committed && stopped )); then
  echo "Update interrupted. Restoring previous code. Backup directory: $snap" >&2
  if [[ -d $old ]]; then
   systemctl stop "${units[@]}"
   if [[ -d $appdir ]]; then mv -T "$appdir" "$next" || exit 2; fi
   mv -T "$old" "$appdir" || exit 2
  fi
  systemctl start "${units[@]}" || echo 'Manual service recovery required!' >&2
 fi
 rm -rf -- "$next" "$work"
 exit "$rc"
}
trap recover EXIT
trap 'exit 1' INT TERM HUP
printf '[1/4] Checking staged release\n'
install -d -m 755 "$next"
cp -a "$appdir/venv" "$next/"
if (( deps )); then
 umask 022
 "$next/venv/bin/python" -m pip install --disable-pip-version-check --no-input -q -r requirements.txt
 "$next/venv/bin/python" -m pip check
 umask 077
fi
cp -a app.py core.py worker.py restore_cli.py studio.py showcase.py content.py academy.py growth.py smart.py monitor.py templates static requirements.txt deploy/preflight.py "$next/"
printf '%s\n' "$hash" >"$next/.release"
(cd "$next" && runuser -u tisa -- env BASE_URL="$url" PYTHONDONTWRITEBYTECODE=1 "$next/venv/bin/python" preflight.py --offline)
printf '[2/4] Offline snapshot: %s\n' "$snap"
printf '%s\n' "${units[@]}" >"$snap/services"
stopped=1
systemctl stop "${units[@]}"
for unit in "${units[@]}"; do if systemctl is-active --quiet "$unit"; then fail "Still running: $unit"; fi; done
tar --numeric-owner -cpf "$snap/full.tar" -C / "${data#/}" "${state#/}" "${appdir#/}" "${conf#/}" etc/systemd/system/tisa.service etc/systemd/system/tisa@.service
(cd "$snap" && tar -tf full.tar >/dev/null && sha256sum full.tar >SHA256SUMS && sha256sum -c SHA256SUMS)
sync -f "$snap/full.tar"
echo '[3/4] Switching application only'
mv -T "$appdir" "$old"
mv -T "$next" "$appdir"
systemctl start "${units[@]}"
echo '[4/4] Checking HTTPS and services'
ok=0
for attempt in {1..15}; do
 if curl -q "${tls[@]}" -fsS --noproxy '*' --max-time 5 --resolve "$host:443:127.0.0.1" "$url/login" >response 2>/dev/null && grep -q 'ورود به حساب' response; then ok=1;break; fi
 sleep 1
done
(( ok )) || fail 'Login check failed.'
for path in tools/ras sitemap.xml llms.txt; do
 curl -q "${tls[@]}" -fsS --noproxy '*' --max-time 12 --resolve "$host:443:127.0.0.1" "$url/$path" >response
 grep -q 'tools/ras' response || fail "Missing growth route: $path"
done
for f in app.js style.css tools.js public.css; do
 curl -q "${tls[@]}" -fsS --noproxy '*' --max-time 10 --resolve "$host:443:127.0.0.1" "$url/static/$f" >response
 cmp -s response "static/$f" || fail "Unexpected content: $f"
done
for unit in nginx "${units[@]}"; do systemctl is-active --quiet "$unit" || fail "Service check failed: $unit"; done
if [[ " ${units[*]} " != *" tisa@monitor "* ]]; then
 systemctl enable --now tisa@monitor && systemctl is-active --quiet tisa@monitor || { systemctl disable --now tisa@monitor || true; fail 'Monitor failed'; }
fi
committed=1
rm -rf -- "$old"
echo "TISA CHECKYAR 4.1.2 OK: $url"
echo "Private offline backup: $snap/full.tar"
