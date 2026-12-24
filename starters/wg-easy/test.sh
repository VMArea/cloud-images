#!/usr/bin/env bash
# Checks a server created from the wg-easy image. Run as root inside it, once before and once after a reboot.
# Signs in with the first password, so run it before anyone changes that.
set -euo pipefail
fail() { echo "FAIL: $*" >&2; exit 1; }
note=/root/vmarea-starter.txt

for _ in $(seq 1 90); do
  [ -e /var/lib/vmarea/wg-easy.done ] && break
  sleep 2
done
[ -e /var/lib/vmarea/wg-easy.done ] || fail "first boot setup did not finish"
for unit in docker qemu-guest-agent; do systemctl is-active --quiet "$unit" || fail "$unit is not running"; done
compose() { docker compose --project-directory /opt/wg-easy --env-file /opt/wg-easy/images.env "$@"; }
[ "$(compose ps --status running --services | sort | xargs)" = "caddy wg-easy" ] || fail "containers are not running"
compose exec -T wg-easy wg show interfaces | grep -qw wg0 || fail "no WireGuard interface"
[ "$(sysctl -n net.ipv4.ip_forward)" = 1 ] || fail "IP forwarding is off"
ss -lunH | awk '{print $4}' | grep -q ':51820$' || fail "nothing on 51820/udp"
ss -ltnH | awk '{print $4}' | grep -q ':51821$' || fail "nothing on 51821/tcp"
! ss -ltnH | awk '{print $4}' | grep -qE ':(80|443|2375|2376)$' || fail "unexpected open port"

[ "$(stat -c %a "$note")" = 600 ] || fail "$note is readable by others"
[ ! -e /opt/wg-easy/init.env ] || fail "the first password is still in init.env"
[ ! -e /var/lib/vmarea/wg-easy.password ] || fail "the first password is still in a second file"
! docker inspect wg-easy --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -qE '^INIT_(USERNAME|PASSWORD|HOST)=' || fail "the first password is still in the container"

url=$(sed -n 's/^Web page: *//p' "$note")
password=$(sed -n 's/^Password: *//p' "$note")
address=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
[ "$url" = "https://$address:51821" ] || fail "the web address in $note is not this server"
grep -q "^$(openssl x509 -in /opt/wg-easy/tls/cert.pem -noout -fingerprint -sha256 | cut -d= -f2)\$" "$note" || fail "wrong fingerprint"
code() { curl -sk -o /dev/null -w '%{http_code}' --max-time 10 "$@" || true; }
[ "$(code "$url/login")" = 200 ] || fail "the web page does not answer"
[ "$(code "http://$address:51821/")" = 400 ] || fail "plain HTTP is answered"
sign_in() { printf '{"username":"admin","password":"%s","remember":false}' "$1" | code -H 'content-type: application/json' --data-binary @- "$url/api/auth/password"; }
[ "$(sign_in "$password")" = 200 ] || fail "the password does not work"
[ "$(sign_in wrong-password-0000)" = 401 ] || fail "a wrong password is accepted"
grep -q '^wg-easy is ready' <<<"$(run-parts /etc/update-motd.d 2>/dev/null)" || fail "no login message"
echo "ok: wg-easy image"
