<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner-light.png" alt="VMArea cloud images: tested and signed, for KVM and QEMU" width="100%">
</picture>

# Cloud images

[![CI](https://img.shields.io/github/actions/workflow/status/VMArea/cloud-images/check.yml?branch=main&label=CI&style=flat-square&labelColor=0B0C0E)](https://github.com/VMArea/cloud-images/actions/workflows/check.yml)
[![Update check](https://img.shields.io/github/actions/workflow/status/VMArea/cloud-images/watch.yml?branch=main&label=update%20check&style=flat-square&labelColor=0B0C0E)](https://github.com/VMArea/cloud-images/actions/workflows/watch.yml)
[![Downloads](https://img.shields.io/github/downloads/VMArea/cloud-images/total?label=downloads&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://github.com/VMArea/cloud-images/releases)
[![License: MIT](https://img.shields.io/github/license/VMArea/cloud-images?style=flat-square&labelColor=0B0C0E&color=C6F432)](LICENSE)

Ready-to-boot qcow2 images for KVM and QEMU with cloud-init, built from each distribution's official image, then booted, tested and signed.

<p>
  <a href="https://images.vmarea.com"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/download-dark.svg"><img src=".github/assets/download-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Download</a>&nbsp;&nbsp;
  <a href="docs"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/docs-dark.svg"><img src=".github/assets/docs-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Docs</a>&nbsp;&nbsp;
  <a href="SECURITY.md"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/security-dark.svg"><img src=".github/assets/security-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Security</a>&nbsp;&nbsp;
  <a href="https://github.com/VMArea/cloud-images/issues"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/support-dark.svg"><img src=".github/assets/support-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Issues</a>
</p>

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

[images.vmarea.com](https://images.vmarea.com) has the current build of each one, with test results and waiting updates. We compare the images with the package repositories several times a day and rebuild when an update needs it.

A deprecated version no longer gets fixes from its vendor. It stays available, but move to a newer one.

## Quick start

Set `IMAGE` to a build from [images.vmarea.com](https://images.vmarea.com). This downloads it, checks the signature and boots it:

```sh
IMAGE=debian-13-20261224.4
URL=https://github.com/VMArea/cloud-images/releases/download/$IMAGE
curl -fL --remote-name-all "$URL/$IMAGE.qcow2" "$URL/SHA256SUMS" "$URL/SHA256SUMS.sigstore.json"

cosign verify-blob --bundle SHA256SUMS.sigstore.json \
  --certificate-identity https://github.com/VMArea/cloud-images/.github/workflows/build.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS

printf '#cloud-config\nuser: root\npassword: change-me\nchpasswd: {expire: false}\n' > user-data
cloud-localds seed.iso user-data
qemu-img resize "$IMAGE.qcow2" 20G
qemu-system-x86_64 -enable-kvm -m 2048 -nographic -nic user,model=virtio \
  -drive file="$IMAGE.qcow2",if=virtio -drive file=seed.iso,if=virtio,format=raw
```

Log in as `root` with the password from `user-data`. The disk grows to 20 GB on the first boot. You need [cosign](https://docs.sigstore.dev/cosign/system_config/installation/), QEMU and `cloud-localds` (package `cloud-image-utils` on Debian and Ubuntu). There are [other ways to verify an image](docs/signing.md).

## What's in an image

- cloud-init and the QEMU guest agent, ready for a password, SSH keys, hostname and network
- a swap file on servers with up to 8 GiB of RAM, UTC and the `en_US.UTF-8` locale
- curl, wget, nano, vim and unzip
- no machine ID, SSH host keys or logs from the build

Linux images install updates on the first boot and then once a day. They never restart by themselves, so a new kernel waits until you do.

| System | Installed every day |
|---|---|
| Debian, AlmaLinux, Rocky Linux, openSUSE Leap | Security updates |
| Fedora, CentOS Stream, Arch Linux | All updates |
| FreeBSD | Nothing after the first boot. Use `freebsd-update` and `pkg upgrade` |

Turn this off with `vmarea-auto-updates off`.

## Build one yourself

On Linux with KVM:

```sh
./build os/debian/13.yaml
```

[docs/building.md](docs/building.md) lists the requirements and explains how to test the result. There are recipes for Ubuntu and [Windows Server](windows) as well. We do not publish those images, because Ubuntu's trademark policy and Windows licensing do not allow it.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems as described in [SECURITY.md](SECURITY.md), which also says how fast we rebuild after a fix. [docs/automation.md](docs/automation.md) explains what a build must pass before it is published.

## License

The build scripts are [MIT](LICENSE) licensed. Copyright 2026 RENEWBYTE LABS LTD. Each distribution keeps its own licenses and trademarks. We are not affiliated with the distributions, and they do not endorse these images.
