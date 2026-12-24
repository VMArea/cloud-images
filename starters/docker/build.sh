#!/usr/bin/env bash
# Installs Docker Engine, buildx and compose on a fresh Ubuntu 24.04 server that becomes the Docker image. Run as root.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=starters/docker/versions.env
. "$here/versions.env"
. /etc/os-release
[ "$ID $VERSION_ID $(dpkg --print-architecture)" = "ubuntu 24.04 amd64" ] || { echo "needs Ubuntu 24.04 amd64" >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get -y -q dist-upgrade
apt-get -y -q install --no-install-recommends ca-certificates curl gnupg jq openssl
install -m 0755 -d /etc/apt/keyrings /etc/docker
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
[ "$(gpg --show-keys --with-colons /etc/apt/keyrings/docker.asc | awk -F: '$1=="fpr"{print $10; exit}')" = "$DOCKER_GPG_FINGERPRINT" ]
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" >/etc/apt/sources.list.d/docker.list
apt-get update -q

install -m 0644 "$here/daemon.json" /etc/docker/daemon.json

wanted=()
for entry in "${DOCKER_PACKAGES[@]}"; do
  read -r name version _ <<<"$entry"
  wanted+=("$name=$version")
done
apt-get clean
apt-get -y -q install --download-only --reinstall "${wanted[@]}"
for entry in "${DOCKER_PACKAGES[@]}"; do
  read -r name version sum <<<"$entry"
  echo "$sum  /var/cache/apt/archives/${name}_${version//:/%3a}_amd64.deb" | sha256sum -c -
done
apt-get -y -q install "${wanted[@]}"
systemctl enable docker.service containerd.service
systemctl restart docker.service

install -m 0755 "$here/motd" /etc/update-motd.d/60-vmarea-docker
install -m 0600 "$here/starter.txt" /root/vmarea-starter.txt
