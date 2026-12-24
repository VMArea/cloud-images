#!/usr/bin/env bash
# Last step on a build server: removes keys, identifiers, logs and state so that every server from the image makes its own. Power off afterwards.
set -euo pipefail

if command -v docker >/dev/null; then
  [ -z "$(docker ps -aq)$(docker volume ls -q)" ] || { echo "containers or volumes left, start again from a fresh server" >&2; exit 1; }
  systemctl stop docker.socket docker.service containerd.service
  rm -f /var/lib/docker/engine-id /etc/docker/key.json
fi
rm -rf /opt/wg-easy/tls /opt/wg-easy/init.env /var/lib/vmarea/wg-easy.* /root/vmarea-wg-easy.log
apt-get -y -q autoremove --purge
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*
rm -f /etc/ssh/ssh_host_*
# The build server's own password must not work on a customer's server.
usermod -p '!' root
rm -f /root/.ssh/authorized_keys /root/.bash_history /home/*/.bash_history /var/lib/systemd/random-seed
cloud-init clean --logs --seed
journalctl --rotate >/dev/null
journalctl --vacuum-time=1s >/dev/null
find /var/log -type f -exec truncate -s 0 {} +
truncate -s 0 /etc/machine-id
rm -f /var/lib/dbus/machine-id
ln -sf /etc/machine-id /var/lib/dbus/machine-id
sync
