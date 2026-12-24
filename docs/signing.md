# How to verify an image

New builds are signed without a long-lived key. The release workflow of this repository proves its identity to [Sigstore](https://www.sigstore.dev) with a certificate that is valid for a few minutes, and the signature is recorded in a public log. There is no key that can be lost or stolen.

A valid signature proves that our release workflow made the file from the `main` branch. It does not prove that the software in it has no faults.

## With cosign

Download the image, `SHA256SUMS` and `SHA256SUMS.sigstore.json` from the same release into one folder:

```sh
cosign verify-blob --bundle SHA256SUMS.sigstore.json \
  --certificate-identity https://github.com/VMArea/cloud-images/.github/workflows/build.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS
```

Both commands must succeed. `publish/verify <folder>` runs the two.

## With the GitHub command line

This also shows the commit and the run that built the image:

```sh
gh attestation verify debian-13-20261223.12.qcow2 --repo VMArea/cloud-images \
  --signer-workflow VMArea/cloud-images/.github/workflows/build.yml --source-ref refs/heads/main
```

Add `--predicate-type https://spdx.dev/Document/v2.3` to check the software list. The file `<build>.provenance.json` in each release is the same record for use without a network, with `--bundle`.

## Older releases

Release 2026.11.03 was signed with a key. That key is no longer in use and signs nothing new. Its public half stays in [publish/cosign.pub](../publish/cosign.pub).

The list `SHA256SUMS` of that release was replaced after it was signed, so this check **fails** for the list that is online now:

```sh
publish/verify --key publish/cosign.pub <folder>
```

Do not rely on the signature of that release. Use a newer build.

## Private builder

Images that we do not publish are signed with a separate key that only our own platform trusts. A signature by that key never means that an image was published here. `publish/sign` never creates a key: if a key is missing, it stops.
