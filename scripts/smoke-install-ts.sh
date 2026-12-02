#!/usr/bin/env bash
# Isolated TypeScript install smoke (Task 001-26, ARCHITECTURE section 10.2 gate 2).
#
# Installs inguard into fresh temp projects OUTSIDE the repo tree via two paths and exercises it
# from ESM (.mjs) and CJS (.cjs):
#   1. `npm pack` tarball           (the `--ignore-scripts` distribution path)
#   2. `git+file://<repo>#<HEAD>`   (the git-tag path; `prepare` builds dist inside npm's clone)
# Smoke per path: all ten `inguard/<pkg>` subpaths + the root import, verifyAssetPins(),
# loadPolicy(default-v1 from the PACKAGED assets), normalize(), require('inguard/package.json'),
# no .map files, schemas/ and assets/ inside the installed package, schemas/archive absent from the
# pack listing and the installed package (Task 002-01), installed copy not a symlink
# into the repo.
#
# The git+file path installs the COMMITTED HEAD only (uncommitted changes are not included). A
# repository without any commit cannot take that path: the script FAILS unless the operator opts
# out explicitly with INGUARD_SMOKE_SKIP_GIT=1 (never implied by CI or any other variable).
#
# Env: INGUARD_SMOKE_SKIP_GIT=1 skips the git+file path (loudly); INGUARD_SMOKE_KEEP=1 keeps the temp dir (debugging). Needs network for ajv/yaml (npm registry).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/inguard-smoke-ts.XXXXXX")"
# Resolve symlinks (macOS /var -> /private/var) so containment checks compare real paths.
WORK="$(cd "$WORK" && pwd -P)"
cleanup() {
  if [ "${INGUARD_SMOKE_KEEP:-}" = "1" ]; then
    echo "smoke-install-ts: keeping $WORK" >&2
  else
    rm -rf "$WORK"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

case "$WORK" in "$REPO_ROOT"/*) echo "smoke-install-ts: temp dir inside the repo tree" >&2; exit 1 ;; esac

# Hermetic npm config: an empty user config keeps a developer's ~/.npmrc (e.g. `allow-scripts`, which
# breaks npm's nested git-dependency preparation) out of the smoke. The public registry is used.
: > "$WORK/npmrc"
export NPM_CONFIG_USERCONFIG="$WORK/npmrc"

log() { echo "[smoke-install-ts] $*"; }
fail() { echo "[smoke-install-ts] FAIL: $*" >&2; exit 1; }

NPM_FLAGS=(--no-audit --no-fund --loglevel=error)

# --- smoke programs (written once, copied into each isolated project) ------------------------
SMOKE_DIR="$WORK/smoke-src"
mkdir -p "$SMOKE_DIR"

cat > "$SMOKE_DIR/smoke.mjs" <<'JS'
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import * as root from 'inguard';
import * as core from 'inguard/core';
import * as normalizeMod from 'inguard/normalize';
import * as rules from 'inguard/rules';
import * as secrets from 'inguard/secrets';
import * as fenceMod from 'inguard/fence';
import * as detectors from 'inguard/detectors';
import * as span from 'inguard/span';
import * as output from 'inguard/output';
import * as toolPolicy from 'inguard/tool_policy';
import * as evalKit from 'inguard/eval-kit';

const mods = { root, core, normalize: normalizeMod, rules, secrets, fence: fenceMod, detectors, span, output, tool_policy: toolPolicy, 'eval-kit': evalKit };
for (const [name, m] of Object.entries(mods)) {
  if (Object.keys(m).length === 0) throw new Error(`ESM inguard/${name} has no exports`);
}

const require = createRequire(import.meta.url);
const pkg = require('inguard/package.json');
if (pkg.name !== 'inguard') throw new Error('package.json name mismatch');
if (root.PACKAGE_VERSION !== pkg.version) {
  throw new Error(`ESM PACKAGE_VERSION ${root.PACKAGE_VERSION} differs from installed package.json ${pkg.version}`);
}

fenceMod.verifyAssetPins();
const policyPath = root.resolvePackagePath('assets', 'policies', 'default-v1.yaml');
const installed = fs.realpathSync(path.dirname(require.resolve('inguard/package.json')));
if (!fs.realpathSync(policyPath).startsWith(installed + path.sep)) {
  throw new Error(`default-v1 resolved outside the installed package: ${policyPath}`);
}
const handle = core.loadPolicy(fs.readFileSync(policyPath, 'utf8'));
if (!handle || typeof handle !== 'object') throw new Error('loadPolicy returned no handle');
const n = normalizeMod.normalize('He\u200bllo');
if (n.text !== 'Hello') throw new Error(`normalize mismatch: ${JSON.stringify(n.text)}`);
console.log(`ESM ok (package.json ${pkg.version}, PACKAGE_VERSION ${root.PACKAGE_VERSION})`);
JS

cat > "$SMOKE_DIR/smoke.cjs" <<'JS'
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const subpaths = ['', '/core', '/normalize', '/rules', '/secrets', '/fence', '/detectors', '/span', '/output', '/tool_policy', '/eval-kit'];
const m = {};
for (const s of subpaths) {
  m[s] = require(`inguard${s}`);
  if (Object.keys(m[s]).length === 0) throw new Error(`CJS inguard${s} has no exports`);
}
const pkg = require('inguard/package.json');
if (pkg.name !== 'inguard') throw new Error('package.json name mismatch');
if (m[''].PACKAGE_VERSION !== pkg.version) {
  throw new Error(`CJS PACKAGE_VERSION ${m[''].PACKAGE_VERSION} differs from installed package.json ${pkg.version}`);
}

m['/fence'].verifyAssetPins();
const policyPath = m[''].resolvePackagePath('assets', 'policies', 'default-v1.yaml');
const installed = fs.realpathSync(path.dirname(require.resolve('inguard/package.json')));
if (!fs.realpathSync(policyPath).startsWith(installed + path.sep)) {
  throw new Error(`default-v1 resolved outside the installed package: ${policyPath}`);
}
const handle = m['/core'].loadPolicy(fs.readFileSync(policyPath, 'utf8'));
if (!handle || typeof handle !== 'object') throw new Error('loadPolicy returned no handle');
const n = m['/normalize'].normalize('He\u200bllo');
if (n.text !== 'Hello') throw new Error(`normalize mismatch: ${JSON.stringify(n.text)}`);
console.log(`CJS ok (package.json ${pkg.version}, PACKAGE_VERSION ${m[''].PACKAGE_VERSION})`);
JS

# --- per-install checks -------------------------------------------------------------------------
check_install() {
  local label="$1" proj="$2"
  local pkgdir="$proj/node_modules/inguard"
  [ -d "$pkgdir" ] || fail "$label: $pkgdir missing"
  [ ! -L "$pkgdir" ] || fail "$label: installed package is a symlink (not an isolated copy)"
  [ -d "$pkgdir/schemas" ] || fail "$label: schemas/ missing from installed package"
  [ ! -e "$pkgdir/schemas/archive" ] || fail "$label: schemas/archive shipped in the installed package"
  [ -d "$pkgdir/assets" ] || fail "$label: assets/ missing from installed package"
  [ -f "$pkgdir/assets/policies/default-v1.yaml" ] || fail "$label: default-v1.yaml missing"
  local maps
  maps="$(find "$pkgdir" -name '*.map' -print | head -5)"
  [ -z "$maps" ] || fail "$label: source maps shipped: $maps"
  cp "$SMOKE_DIR/smoke.mjs" "$SMOKE_DIR/smoke.cjs" "$proj/"
  (cd "$proj" && node smoke.mjs) || fail "$label: ESM smoke failed"
  (cd "$proj" && node smoke.cjs) || fail "$label: CJS smoke failed"
  log "$label: OK"
}

new_project() {
  local dir="$WORK/$1"
  mkdir -p "$dir"
  printf '{"name":"inguard-smoke-%s","version":"0.0.0","private":true}\n' "$1" > "$dir/package.json"
  echo "$dir"
}

# --- path 1: npm pack tarball --------------------------------------------------------------------
PACK_DIR="$WORK/pack"
mkdir -p "$PACK_DIR"
PACK_FLAGS=("${NPM_FLAGS[@]}")
if [ -f "$REPO_ROOT/dist/esm/index.js" ] && [ -f "$REPO_ROOT/dist/cjs/index.js" ]; then
  # dist already built (CI runs `npm run build` first): do not rebuild/clean it in place.
  PACK_FLAGS+=(--ignore-scripts)
else
  log "dist/ missing: npm pack will run the prepare script (build) in the repo"
fi
log "npm pack -> $PACK_DIR"
(cd "$REPO_ROOT" && npm pack "${PACK_FLAGS[@]}" --pack-destination "$PACK_DIR" >/dev/null)
TARBALL="$(find "$PACK_DIR" -maxdepth 1 -name 'inguard-*.tgz' | head -1)"
[ -n "$TARBALL" ] || fail "npm pack produced no tarball"
# Capture the listing first: `tar | grep -q` can die of SIGPIPE under pipefail.
TAR_LISTING="$(tar -tzf "$TARBALL")"
if grep -q '\.map$' <<<"$TAR_LISTING"; then fail "tarball contains .map files"; fi
# schemas/archive (stored inguard.*/1 schemas, Task 002-01) must never ship.
if grep -q 'schemas/archive' <<<"$TAR_LISTING"; then fail "tarball contains schemas/archive"; fi
log "tarball: schemas/archive absent from the npm pack listing"

PROJ_TGZ="$(new_project tarball)"
(cd "$PROJ_TGZ" && npm install "${NPM_FLAGS[@]}" "$TARBALL")
check_install "tarball" "$PROJ_TGZ"

# --- path 2: git+file:// checkout ----------------------------------------------------------------
if ! HEAD_SHA="$(git -C "$REPO_ROOT" rev-parse --verify -q HEAD 2>/dev/null)"; then
  echo "[smoke-install-ts] the repository has no commit yet: npm clones committed content only, so git+file:// cannot be tested." >&2
  if [ "${INGUARD_SMOKE_SKIP_GIT:-}" = "1" ]; then
    echo "[smoke-install-ts] SKIP git+file:// path (INGUARD_SMOKE_SKIP_GIT=1). The tarball path passed." >&2
    exit 0
  fi
  fail "commit (or tag) the tree and re-run, or set INGUARD_SMOKE_SKIP_GIT=1 to skip the git+file:// path explicitly"
fi
PROJ_GIT="$(new_project git)"
log "npm install git+file://$REPO_ROOT#${HEAD_SHA:0:12}"
(cd "$PROJ_GIT" && npm install "${NPM_FLAGS[@]}" "git+file://$REPO_ROOT#$HEAD_SHA")
check_install "git+file" "$PROJ_GIT"

log "all install paths passed"
