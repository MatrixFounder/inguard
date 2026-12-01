#!/usr/bin/env bash
# Isolated Python install smoke (Task 001-26, ARCHITECTURE section 10.2 gate 3).
#
# Builds the wheel AND sdist with `python -m build` into a temp dir (never ./dist), then installs
# each into its own fresh venv OUTSIDE the repo tree and runs from a temp cwd with `python -I`
# (no cwd / PYTHONPATH leakage):
#   - wheel  + [sidecar] extra : imports every inguard.* package incl. inguard.sidecar
#   - sdist  (base install)    : imports every inguard.* package except inguard.sidecar
# Smoke per venv: verify_asset_pins(), load_policy(default-v1 from the BUNDLED assets), normalize(),
# inguard._bundled/{schemas,assets} exist inside site-packages, schemas/archive is absent from the
# wheel, the sdist and the installed _bundled/schemas (Task 002-01), the module is not loaded from the repo.
#
# Every venv (build venv and both install venvs) first gets the hash-pinned pip from
# scripts/requirements-pip.lock (pip's vendored certifi must not trust the revoked emSign root,
# GHSA-6q48-6c7w-9gw2). The build runs with --no-isolation inside a venv holding
# docker/requirements-build.lock (hash-locked build + hatchling), so no unpinned bootstrap pip
# (ensurepip) ever fetches build requirements.
#
# Env: PYTHON (interpreter used only to create the venvs; else INGUARD_PYTHON; else
# <repo>/.venv/bin/python; else python3), INGUARD_SMOKE_KEEP=1 keeps the temp dir. Needs network
# (PyPI) for the install venvs' dependencies.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
elif [ -n "${INGUARD_PYTHON:-}" ]; then
  PY="$INGUARD_PYTHON"
elif [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
else
  PY=python3
fi
WORK="$(mktemp -d "${TMPDIR:-/tmp}/inguard-smoke-py.XXXXXX")"
WORK="$(cd "$WORK" && pwd -P)"
cleanup() {
  if [ "${INGUARD_SMOKE_KEEP:-}" = "1" ]; then
    echo "smoke-install-py: keeping $WORK" >&2
  else
    rm -rf "$WORK"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

case "$WORK" in "$REPO_ROOT"/*) echo "smoke-install-py: temp dir inside the repo tree" >&2; exit 1 ;; esac

log() { echo "[smoke-install-py] $*"; }
fail() { echo "[smoke-install-py] FAIL: $*" >&2; exit 1; }

command -v "$PY" >/dev/null 2>&1 || fail "interpreter '$PY' not found (set PYTHON)"
log "interpreter: $("$PY" --version 2>&1) ($PY)"

# Do not let a developer's pip config / env change resolution or the venv rule inside the smoke venvs.
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME

PIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"
BUILD_LOCK="$REPO_ROOT/docker/requirements-build.lock"
[ -f "$PIP_LOCK" ] || fail "missing $PIP_LOCK"
[ -f "$BUILD_LOCK" ] || fail "missing $BUILD_LOCK"

# --- build ---------------------------------------------------------------------------------------
BUILD_VENV="$WORK/venv-build"
log "creating the build venv (hash-pinned pip, hash-locked build toolchain)"
"$PY" -m venv "$BUILD_VENV"
"$BUILD_VENV/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$PIP_LOCK"
"$BUILD_VENV/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$BUILD_LOCK"
DIST="$WORK/dist"
mkdir -p "$DIST"
log "python -m build --no-isolation --wheel --sdist --outdir $DIST"
(cd "$REPO_ROOT" && "$BUILD_VENV/bin/python" -m build --no-isolation --wheel --sdist --outdir "$DIST" "$REPO_ROOT")
WHEEL="$(find "$DIST" -maxdepth 1 -name 'inguard-*.whl' | head -1)"
SDIST="$(find "$DIST" -maxdepth 1 -name 'inguard-*.tar.gz' | head -1)"
[ -n "$WHEEL" ] || fail "no wheel built"
[ -n "$SDIST" ] || fail "no sdist built"

# schemas/archive (stored inguard.*/1 schemas, Task 002-01) must be absent from both artifacts.
# Capture listings first: `| grep -q` can die of SIGPIPE under pipefail.
WHEEL_LISTING="$("$PY" -I -c 'import sys, zipfile; print("\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))' "$WHEEL")"
SDIST_LISTING="$(tar -tzf "$SDIST")"
grep -q 'inguard/_bundled/schemas/' <<<"$WHEEL_LISTING" || fail "wheel has no bundled schemas (listing broken?)"
if grep -q 'schemas/archive' <<<"$WHEEL_LISTING"; then fail "wheel contains schemas/archive"; fi
grep -q '/schemas/' <<<"$SDIST_LISTING" || fail "sdist has no schemas (listing broken?)"
if grep -q 'schemas/archive' <<<"$SDIST_LISTING"; then fail "sdist contains schemas/archive"; fi
log "wheel and sdist: schemas/archive absent"
# The wheel carries exactly the nine runtime schemas (Task 002-02).
WHEEL_SCHEMA_COUNT="$(grep -c '^inguard/_bundled/schemas/[^/]*\.schema\.json$' <<<"$WHEEL_LISTING" || true)"
[ "$WHEEL_SCHEMA_COUNT" = "9" ] || fail "wheel holds $WHEEL_SCHEMA_COUNT runtime schemas, expected 9"
for s in rules doc; do
  grep -q "^inguard/_bundled/schemas/$s\.schema\.json\$" <<<"$WHEEL_LISTING" || fail "wheel misses schemas/$s.schema.json"
done
log "wheel: nine runtime schemas bundled (incl. rules, doc)"

# --- smoke program -------------------------------------------------------------------------------
cat > "$WORK/smoke.py" <<'PY'
import importlib
import sys
from pathlib import Path

with_sidecar = sys.argv[1] == "sidecar"
repo_root = Path(sys.argv[2]).resolve()

names = ["inguard", "inguard.core", "inguard.normalize", "inguard.rules", "inguard.secrets",
         "inguard.fence", "inguard.detectors", "inguard.span", "inguard.output",
         "inguard.tool_policy", "inguard.eval_kit"]
if with_sidecar:
    names.append("inguard.sidecar")
for name in names:
    importlib.import_module(name)

import inguard
from inguard._resources import get_resource_dir
from inguard.core import load_policy
from inguard.fence import verify_asset_pins
from inguard.normalize import normalize

pkg_dir = Path(inguard.__file__).resolve().parent
if repo_root in pkg_dir.parents:
    raise SystemExit(f"inguard imported from the repo tree: {pkg_dir}")
if "site-packages" not in pkg_dir.parts:
    raise SystemExit(f"inguard not imported from site-packages: {pkg_dir}")
for sub in ("schemas", "assets"):
    if (pkg_dir / "_bundled" / sub / "archive").exists():
        raise SystemExit(f"_bundled/{sub}/archive shipped in installed package")
    if not (pkg_dir / "_bundled" / sub).is_dir():
        raise SystemExit(f"_bundled/{sub} missing in installed package")
    if (pkg_dir / "_bundled" / sub) != get_resource_dir(sub).resolve():
        raise SystemExit(f"get_resource_dir({sub!r}) does not point at _bundled/{sub}")

verify_asset_pins()
policy_path = get_resource_dir("assets") / "policies" / "default-v1.yaml"
handle = load_policy(policy_path.read_text("utf-8"))
if handle is None:
    raise SystemExit("load_policy returned nothing")
text = normalize("He\u200bllo").text
if text != "Hello":
    raise SystemExit(f"normalize mismatch: {text!r}")
print(f"python ok ({'wheel+sidecar' if with_sidecar else 'base'}, {len(names)} modules, inguard {inguard.PACKAGE_VERSION})")
PY

run_venv() {
  local label="$1" target="$2" mode="$3"
  local venv="$WORK/venv-$label"
  log "$label: creating venv and installing $(basename "$target")"
  "$PY" -m venv "$venv"
  "$venv/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$PIP_LOCK"
  "$venv/bin/python" -m pip install --quiet --disable-pip-version-check "$target"
  local cwd="$WORK/cwd-$label"
  mkdir -p "$cwd"
  (cd "$cwd" && "$venv/bin/python" -I "$WORK/smoke.py" "$mode" "$REPO_ROOT") || fail "$label smoke failed"
  log "$label: OK"
}

run_venv wheel "${WHEEL}[sidecar]" sidecar
run_venv sdist "$SDIST" base

log "all install paths passed"
