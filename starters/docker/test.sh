#!/usr/bin/env bash
# Checks a server created from the Docker image. Run as root inside it, once before and once after a reboot.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=starters/docker/versions.env
. "$here/versions.env"
fail() { echo "FAIL: $*" >&2; exit 1; }

for unit in docker containerd qemu-guest-agent; do
  systemctl is-active --quiet "$unit" || fail "$unit is not running"
done
systemctl is-enabled --quiet docker || fail "docker is not enabled"
for entry in "${DOCKER_PACKAGES[@]}"; do
  read -r name version _ <<<"$entry"
  [ "$(dpkg-query -W -f='${Version}' "$name")" = "$version" ] || fail "$name is not $version"
done
docker buildx version >/dev/null || fail "buildx"
docker compose version >/dev/null || fail "compose"
[ "$(docker info --format '{{.LoggingDriver}}')" = json-file ] || fail "log driver"
jq -e '."log-opts"."max-size" and ."log-opts"."max-file"' /etc/docker/daemon.json >/dev/null || fail "log limit"
! ss -ltnpH | grep -q dockerd || fail "dockerd listens on TCP"
[ -z "$(getent group docker | cut -d: -f4)" ] || fail "a user was added to the docker group"
[ -s /etc/machine-id ] || fail "no machine id"
[ -s /root/vmarea-starter.txt ] || fail "no next steps"
grep -q '^Docker is ready' <<<"$(run-parts /etc/update-motd.d 2>/dev/null)" || fail "no login message"
docker run --rm hello-world >/dev/null || fail "cannot run a container"
docker image rm hello-world >/dev/null
echo "ok: docker image"
