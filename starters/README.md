# Starter images

Ubuntu 24.04 with one application already on it. They are unmanaged: the software belongs to whoever runs the server.

| Image | Contents | Ports besides SSH |
|---|---|---|
| Docker | Docker Engine, CLI, buildx, compose | none |
| wg-easy | Docker, wg-easy, Caddy for HTTPS | 51820/udp, 51821/tcp |

On a fresh Ubuntu 24.04 build server, as root, copy this folder to `/tmp/starters`, then:

```sh
/tmp/starters/docker/build.sh      # or wg-easy/build.sh
/tmp/starters/reset-image.sh
poweroff
```

Do not restart the build server between these steps. Make the image from its disk, create a test server from the image and run `test.sh` of the image in it, before and after a reboot.

Versions are pinned in `versions.env` of each image.

wg-easy makes its password and certificate on the first boot of each server and writes them to `/root/vmarea-starter.txt`.

## Licences

Docker Engine, CLI, containerd, buildx, compose and Caddy: Apache-2.0. wg-easy 15: AGPL-3.0, included unmodified, source at https://github.com/wg-easy/wg-easy. Docker is a trademark of Docker, Inc. WireGuard is a registered trademark of Jason A. Donenfeld. These images are not endorsed by any of them.
