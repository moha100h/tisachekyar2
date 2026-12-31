# Migrate a standard IP installation; never reinstall application data.
[[ -s $state/installed && ! -e $state/pending && -f $state/tisa.env && -f $conf && /etc/nginx/sites-enabled/tisa -ef $conf ]] || fail 'Standard completed installation required.'
url=$(cat "$state/installed")
[[ $(grep '^BASE_URL=' "$state/tisa.env") == "BASE_URL=\"$url\"" ]] || fail 'Stored URLs differ. No changes.'
[[ $url =~ ^https://[0-9.]+$ ]] || { echo "Already on domain: $url. No changes.";exit 0; }
host=${url#https://};cert=$state/ip.crt;key=$state/ip.key
{ echo "server { listen 80; server_name $host; return 301 https://$host\$request_uri; }"; tls_block; } >"$work/expected"
cmp -s "$conf" "$work/expected" || fail 'Custom site detected. No changes.'
nginx -t
units=(tisa tisa@alerts tisa@backup)
if systemctl is-active --quiet tisa@bot;then units+=(tisa@bot);fi
if systemctl is-active --quiet tisa@monitor;then units+=(tisa@monitor);fi
for u in nginx "${units[@]}";do systemctl is-active --quiet "$u" || fail "Check $u";done
ask_domain required
dns_check
SMTP_FROM=$(sed -n 's/^SMTP_FROM="\([^" ]*@[^" ]*\)"$/\1/p' "$state/tisa.env")
[[ -n $SMTP_FROM ]] || fail 'SMTP_FROM unavailable.'
BASE_URL=https://$host
echo "$url -> $BASE_URL | Google callback: $BASE_URL/google/callback"
read -rp 'Accept https://letsencrypt.org/repository/ and switch? Type yes: ' agree
[[ ${agree,,} == yes ]] || fail 'Cancelled'
b=$(mktemp -d "$state/before-domain.XXXXXXXX")
cp -a "$conf" "$state/tisa.env" "$state/installed" "$b/"
echo "Private settings backup: $b"
restart=0
rollback(){
 trap - EXIT HUP INT TERM ERR; set +e
 echo 'Domain change failed. Restoring Tisa settings.' >&2
 cp -a "$b/tisa" "$conf";cp -a "$b/tisa.env" "$state/tisa.env";cp -a "$b/installed" "$state/installed"
 nginx -t && systemctl reload nginx || echo 'Check nginx manually.' >&2
 if ((restart));then systemctl restart "${units[@]}" || echo 'Check services manually.' >&2;fi
 rm -rf -- "$work";exit 1
}
trap rollback EXIT;trap 'exit 1' HUP INT TERM
install -d -m755 /var/www/tisa-acme
{ http_block;cat "$b/tisa"; } >"$conf"
nginx -t;systemctl reload nginx
issue
{ http_block; tls_block; } >"$conf"
nginx -t
sed -i "s|^BASE_URL=.*|BASE_URL=\"$BASE_URL\"|" "$state/tisa.env"
printf '%s\n' "$BASE_URL" >"$state/installed"
restart=1
systemctl restart "${units[@]}";systemctl reload nginx
tls=();ok=0
for attempt in {1..12};do sleep 1;if site_check;then ok=1;break;fi;done
((ok)) || fail 'Domain login or assets failed.'
for u in "${units[@]}";do systemctl is-active --quiet "$u" || fail "Check $u";done
trap - HUP INT TERM;trap 'rm -rf -- "$work"' EXIT
echo "Local HTTPS verified: $BASE_URL/login"
public_check
