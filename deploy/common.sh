ask_domain(){
 while :;do
  IFS= read -rp 'دامنه بدون www اضافی (برای نصب با IP خالی بگذارید): ' domain
  domain=${domain,,}; domain=${domain#https://}; domain=${domain#http://}; domain=${domain%/};domain=${domain%.}
  if [[ -z $domain && ${1:-} != required ]]; then return; fi
  if [[ ${#domain} -le 253 && $domain =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]];then host=$domain;return;fi
  echo 'Invalid domain. مثال: example.ir' >&2
 done
}
dns_check(){
 local ips
 ips=$(getent ahostsv4 "$host" | awk '{print $1}' | sort -u) || fail 'DNS A record unavailable. Set A to the VPS IPv4 and retry.'
 [[ -n $ips ]] || fail 'No IPv4 address found.'
 echo "DNS: $host -> $ips"
 if ! hostname -I | tr ' ' '\n' | grep -Fxq "$ips";then
  echo 'هشدار: نشانی DNS با شبکه محلی یکسان نیست. در NAT مقصد را بررسی کنید. برای نصب ساده، رکورد را روی DNS only بگذارید.'
 fi
}
site_check(){
 local path code
 for path in login static/app.js static/style.css; do
  code=$(curl -q --noproxy '*' --resolve "$host:443:127.0.0.1" "${tls[@]}" -sS --max-time 12 -o "$work/response" -w '%{http_code}' "$BASE_URL/$path") || return 1
  echo "$path: HTTP $code"
  [[ $code == 200 && -s $work/response ]] || return 1
  if [[ $path == login ]];then grep -q 'ورود به حساب' "$work/response" || return 1
  else cmp -s "$work/response" "$appdir/$path" || return 1;fi
 done
}
public_check(){
 local code
 code=$(curl -q --noproxy '*' -sS --max-time 12 -o "$work/public" -w '%{http_code}' "$BASE_URL/login") || code=failed
 if [[ $code == 200 ]] && grep -q 'ورود به حساب' "$work/public";then echo 'Domain login from VPS: OK';else echo "WARNING: local HTTPS works, public login from VPS: $code. Check DNS, NAT, Cloudflare Full (strict), rules and firewall." >&2;fi
}
issue(){
 local dir=/var/www/tisa-acme/.well-known/acme-challenge probe tag
 install -d -m755 "$dir"
 probe=$(mktemp "$dir/tisa.XXXXXXXX");tag=${probe##*/};printf '%s' "$tag" >"$probe";chmod 644 "$probe"
 sleep 1
 if [[ $(curl -q --noproxy '*' --resolve "$host:80:127.0.0.1" -fsS --max-time 6 "http://$host/.well-known/acme-challenge/$tag") != "$tag" ]];then rm -f "$probe";fail 'ACME failed locally. Check conflicting Nginx server_name.';fi
 rm -f "$probe"
 certbot certonly --webroot -w /var/www/tisa-acme --non-interactive --agree-tos --email "$SMTP_FROM" --keep-until-expiring --cert-name "$host" -d "$host" || fail 'SSL failed. Check A, AAAA, DNS only, port 80 and DNS propagation; retry with same file.'
 cert=/etc/letsencrypt/live/$host/fullchain.pem
 key=/etc/letsencrypt/live/$host/privkey.pem
 install -d -m755 /etc/letsencrypt/renewal-hooks/deploy
 printf '#!/bin/sh\nnginx -t && systemctl reload nginx\n' >/etc/letsencrypt/renewal-hooks/deploy/tisa-reload
 chmod 755 /etc/letsencrypt/renewal-hooks/deploy/tisa-reload
 systemctl enable --now certbot.timer
}
http_block(){
 cat <<EOF
server {
 listen 80;
 server_name $host;
 location ^~ /.well-known/acme-challenge/ { root /var/www/tisa-acme; }
 location / { return 301 https://$host\$request_uri; }
}
EOF
}
tls_block(){
 cat <<EOF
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
}
