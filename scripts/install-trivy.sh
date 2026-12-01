#!/usr/bin/env bash
# Verified Trivy installer (Task 002-27a, ARCHITECTURE section 10.2 gate 9). CI only.
# Usage: install-trivy.sh <dest-dir>   -> <dest-dir>/trivy; needs <dest-dir>/cosign (install-cosign.sh first).
# Pins release 0.76.2. Steps: (1) tarball and checksum file match ci/tools.sha256 (override the path
# with INGUARD_TOOLS_SHA256) before anything is extracted; (2) cosign verify-blob of the checksum
# file's sigstore bundle against the Trivy release workflow at tag v0.76.2; (3) the tarball digest
# is listed in the verified checksum file; (4) extract only `trivy`.
set -euo pipefail

VERSION="0.76.2"
TARBALL="trivy_${VERSION}_Linux-64bit.tar.gz"
CHECKSUMS="trivy_${VERSION}_checksums.txt"
COSIGN_ASSET="cosign-linux-amd64"
BUNDLE="${CHECKSUMS}.sigstore.json"
BASE="https://github.com/aquasecurity/trivy/releases/download/v${VERSION}"
IDENTITY="https://github.com/aquasecurity/trivy/.github/workflows/reusable-release.yaml@refs/tags/v${VERSION}"
ISSUER="https://token.actions.githubusercontent.com"

dest="${1:?usage: install-trivy.sh <dest-dir>}"
here="$(CDPATH='' cd -- "$(dirname "${BASH_SOURCE[0]}")" >/dev/null && pwd)"
digests="${INGUARD_TOOLS_SHA256:-$here/../ci/tools.sha256}"
cosign="$dest/cosign"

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
fail() {
  echo "install-trivy: $*" >&2
  exit 1
}

[ -x "$cosign" ] || fail "missing executable ${cosign}; run install-cosign.sh first"
want_tar="$(pinned_digest "$TARBALL")"
want_sums="$(pinned_digest "$CHECKSUMS")"
want_cosign="$(pinned_digest "$COSIGN_ASSET")"
printf '%s' "$want_tar" | grep -Eq '^[0-9a-f]{64}$' || fail "no valid sha256 for ${TARBALL} in ${digests}"
printf '%s' "$want_sums" | grep -Eq '^[0-9a-f]{64}$' || fail "no valid sha256 for ${CHECKSUMS} in ${digests}"
printf '%s' "$want_cosign" | grep -Eq '^[0-9a-f]{64}$' || fail "no valid sha256 for ${COSIGN_ASSET} in ${digests}"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
for f in "$TARBALL" "$CHECKSUMS" "$BUNDLE"; do
  curl -q --fail --silent --show-error --location --proto '=https' --tlsv1.2 --retry 3 --retry-all-errors --connect-timeout 20 --max-time 300 --output "$work/$f" "${BASE}/${f}"
done

# 1. both downloads match the pinned digests, before any extraction
got_tar="$(sha256_of "$work/$TARBALL")"
got_sums="$(sha256_of "$work/$CHECKSUMS")"
[ "$got_tar" = "$want_tar" ] || fail "sha256 mismatch for ${TARBALL}: got ${got_tar}, want ${want_tar}"
[ "$got_sums" = "$want_sums" ] || fail "sha256 mismatch for ${CHECKSUMS}: got ${got_sums}, want ${want_sums}"

# 2. a private copy of cosign (mode 0700 temp dir) is the pinned binary and is the one that runs; then the checksum file is signed by the Trivy release workflow at the pinned tag
cosign_run="$work/cosign"
{ [ -f "$cosign" ] && install -m 0700 "$cosign" "$cosign_run" && [ "$(sha256_of "$cosign_run")" = "$want_cosign" ]; } || fail "${cosign} is not the pinned cosign (sha256 differs from ${COSIGN_ASSET} in ${digests})"
"$cosign_run" verify-blob --bundle "$work/$BUNDLE" --certificate-identity "$IDENTITY" --certificate-oidc-issuer "$ISSUER" "$work/$CHECKSUMS" || fail "cosign verify-blob failed for ${CHECKSUMS}"

# 3. the tarball digest is listed in the verified checksum file
listed="$(awk -v name="$TARBALL" '$2 == name { print $1 }' "$work/$CHECKSUMS")"
[ "$listed" = "$got_tar" ] || fail "${TARBALL} digest is not listed in the verified ${CHECKSUMS}"

# 4. extract only the trivy binary
mkdir -p "$work/x" "$dest"
tar -xzf "$work/$TARBALL" -C "$work/x" trivy
install -m 0755 "$work/x/trivy" "$dest/trivy"
echo "install-trivy: ${dest}/trivy ${VERSION} verified"
