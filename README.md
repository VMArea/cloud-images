<p align="center">
  <img src=".github/assets/banner.png" alt="VMArea cloud images: tested and signed, for KVM and QEMU" width="100%">
</p>

<p align="center">
  <a href="https://github.com/VMArea/cloud-images/releases"><img src="https://img.shields.io/badge/releases-one%20per%20image-0B0C0E" alt="Releases"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/VMArea/cloud-images?color=0B0C0E" alt="MIT licence"></a>
  <a href="https://images.vmarea.com"><img src="https://img.shields.io/badge/status-images.vmarea.com-0B0C0E" alt="Image status"></a>
</p>

Ready-to-boot qcow2 images for KVM and QEMU with cloud-init. Each one starts from the vendor's official image, is verified, customised, booted and tested, then signed. Several times a day we check whether a published image misses an update.

## Images

<!-- versions:start -->
| OS | Versions |
|---|---|
| AlmaLinux | 8, 9, 10 |
| Arch Linux | rolling |
| CentOS Stream | 9, 10 |
| Debian | 12, 13 |
| Fedora | 43 (deprecated), 44, 45 |
| FreeBSD | 14.5, 15.1, 15.2 |
| openSUSE Leap | 16.0, 16.1 |
| Rocky Linux | 8, 9, 10 |
<!-- versions:end -->

Download the current build of each system from [images.vmarea.com](https://images.vmarea.com). It also shows build dates, test results, waiting updates and withdrawn builds. Every build is a release of its own, for example `debian-13-20261223.12`.

Deprecated means that the vendor ships no more fixes. A deprecated version stays available; plan to move to a newer one.

Ubuntu and Windows Server recipes are here too, but those images are not published: Ubuntu's trademark policy and Windows licensing do not allow it. Build them yourself.

## Quick start

Put the image, `SHA256SUMS` and `SHA256SUMS.sigstore.json` of one release into a folder. Check them, then boot with a cloud-init seed:

```sh
cosign verify-blob --bundle SHA256SUMS.sigstore.json \
  --certificate-identity https://github.com/VMArea/cloud-images/.github/workflows/build.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS

printf '#cloud-config\nuser: root\npassword: change-me\nchpasswd: {expire: false}\n' > user-data
cloud-localds seed.iso user-data
image=$(ls debian-13-*.qcow2)
qemu-img resize "$image" 20G
qemu-system-x86_64 -enable-kvm -m 2048 -nic user,model=virtio \
  -drive file="$image",if=virtio -drive file=seed.iso,if=virtio
```

Log in as `root`. The disk grows to fill its size on first boot. Builds from before December 2026 have another signature: see [docs/signing.md](docs/signing.md).

## What's inside

- QEMU guest agent and cloud-init, ready for password, SSH key, hostname and network.
- Security updates on first boot and then every day (Linux). The server is never restarted for them. See [updates](#updates).
- A swap file sized to RAM, UTC and `en_US.UTF-8`.
- A few everyday tools: curl, wget, nano, vim, htop, unzip.
- No machine ID, SSH host keys, logs or build leftovers.

## Updates

New Linux servers install updates once a day at a random time. A new kernel only runs after a restart, and that is your decision.

| System | Every day |
|---|---|
| Debian, Ubuntu | Security updates, with `unattended-upgrades` |
| AlmaLinux, Rocky Linux, openSUSE Leap | Security updates |
| Fedora, CentOS Stream, Arch Linux | All updates |
| FreeBSD | Nothing after the first boot: run `freebsd-update` and `pkg upgrade` yourself |

CentOS Stream and Arch Linux do not mark security updates, so there is no smaller choice for them. Arch Linux can need a hand after a large update.

```sh
vmarea-auto-updates off      # and "on" or "status"
```

## Build it yourself

```sh
./build os/debian/13.yaml
./test output/debian-13-<date>.qcow2
```

Needs Linux with KVM. See [docs/building.md](docs/building.md) for requirements and recipe fields, [TESTING.md](TESTING.md) for the checks, and [windows/](windows/) for Windows Server.

## Security

Every release has a signed `SHA256SUMS`, a record of where it was built, a software list and a vulnerability scan (no software list for FreeBSD). Vendor checksums and signatures are verified before anything is built. A build is only published when every check passes: see [docs/automation.md](docs/automation.md). Report problems as described in [SECURITY.md](SECURITY.md).

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

[MIT](LICENSE). Each distribution keeps its own licences and trademarks.
