# shellcheck shell=bash
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export HERE
export PATH="${PUBLISH_BIN:-$HOME/.local/bin}:$PATH"
export GH_REPO="${GH_REPO:-VMArea/cloud-images}"
ISSUER=https://token.actions.githubusercontent.com
IDENTITY="https://github.com/$GH_REPO/.github/workflows/build.yml@refs/heads/main"
export ISSUER IDENTITY

die() { echo "error: $*" >&2; exit 1; }

need() { for c in "$@"; do command -v "$c" >/dev/null || die "missing $c (run publish/install-tools)"; done; }

is_tag() { [[ $1 =~ ^[a-z][a-z-]*-[0-9a-z.]{1,12}-[0-9]{8}\.[0-9]{1,9}$ ]]; }
