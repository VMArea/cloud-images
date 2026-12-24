# Publishing

The Build workflow runs these programs. Nothing here publishes unless `--yes` is given.

| Program | What it does |
|---|---|
| `install-tools` | Installs syft, grype, cosign and gh in fixed versions with fixed checksums |
| `sbom <image>` | Software list and vulnerability scan. FreeBSD is skipped |
| `sign <dir>` | Writes and signs `SHA256SUMS`. Never creates a key |
| `verify <dir>` | Checks downloaded files |
| `release-image <dir> <tag>` | Makes one release for one build: draft, upload, compare, publish |
| `retention <image>` | Deletes old builds of this image only |
| `withdraw <tag> <reason>` | Marks a build as withdrawn |
| `status <dir>` | Builds the status page from the releases |

`allowed-os.txt` lists the systems that may be published. Ubuntu and Windows are not in it, and `automation/gate` refuses them. `legacy.json` holds the images of release 2026.11.03, which the page shows until a new build replaces them.

See [docs/automation.md](../docs/automation.md) and [docs/signing.md](../docs/signing.md).
