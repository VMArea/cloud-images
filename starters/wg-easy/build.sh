#!/usr/bin/env bash
# Makes the wg-easy image from a fresh Ubuntu 24.04 server: Docker, both container images and the first boot setup. Run as root.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=starters/wg-easy/versions.env
. "$here/versions.env"

"$here/../docker/build.sh"
rm -f /etc/update-motd.d/60-vmarea-docker /root/vmarea-starter.txt

modules=(wireguard ip_tables iptable_nat iptable_filter ip6_tables ip6table_nat ip6table_filter xt_MASQUERADE)
printf '%s\n' "${modules[@]}" >/etc/modules-load.d/wg-easy.conf
printf 'net.ipv4.ip_forward=1\n' >/etc/sysctl.d/90-wg-easy.conf

install -d -m 0700 /opt/wg-easy
install -m 0644 "$here/compose.yml" "$here/Caddyfile" /opt/wg-easy/
install -m 0644 "$here/versions.env" /opt/wg-easy/images.env
install -m 0755 "$here/first-boot" /usr/local/sbin/vmarea-wg-easy-first-boot
install -m 0755 "$here/motd" /etc/update-motd.d/60-vmarea-wg-easy
install -m 0644 "$here/vmarea-wg-easy.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable vmarea-wg-easy.service

docker pull "$WG_EASY_IMAGE"
docker pull "$CADDY_IMAGE"
