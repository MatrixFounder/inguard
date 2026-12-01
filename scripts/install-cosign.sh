#!/usr/bin/env bash
# Verified cosign installer (Task 002-27a, ARCHITECTURE section 10.2 gate 9). CI only.
# Usage: install-cosign.sh <dest-dir>   -> <dest-dir>/cosign (executable)
# Pins release 3.1.6; the sha256 of the binary comes from ci/tools.sha256 (override the path with
# INGUARD_TOOLS_SHA256). A digest mismatch exits non-zero before the file is made executable.
set -euo pipefail

VERSION="3.1.6"
ASSET="cosign-linux-amd64"
URL="https://github.com/sigstore/cosign/releases/download/v${VERSION}/${ASSET}"

dest="${1:?usage: install-cosign.sh <dest-dir>}"
here="$(CDPATH='' cd -- "$(dirname "${BASH_SOURCE[0]}")" >/dev/null && pwd)"
digests="${INGUARD_TOOLS_SHA256:-$here/../ci/tools.sha256}"

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}
pinned_digest() {
  awk -v name="$1" '$2 == name { print $1 }' "$digests"
}

want="$(pinned_digest "$ASSET")"
if ! printf '%s' "$want" | grep -Eq '^[0-9a-f]{64}$'; then
  echo "install-cosign: no valid sha256 for ${ASSET} in ${digests}" >&2
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
curl -q --fail --silent --show-error --location --proto '=https' --tlsv1.2 --retry 3 --retry-all-errors --connect-timeout 20 --max-time 300 --output "$work/$ASSET" "$URL"
got="$(sha256_of "$work/$ASSET")"
if [ "$got" != "$want" ]; then
  echo "install-cosign: sha256 mismatch for ${ASSET}: got ${got}, want ${want}" >&2
  exit 1
fi

mkdir -p "$dest"
install -m 0755 "$work/$ASSET" "$dest/cosign"
echo "install-cosign: ${dest}/cosign ${VERSION} verified"
