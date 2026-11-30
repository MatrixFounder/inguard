# Task 001-01: Repo and Dual-Runtime Build Scaffold

## Use Case Connection

- UC-6: Run library regression suite in CI
- RTM: R-13

<!-- contract:goal -->

## Task Goal

Create the TypeScript and Python build manifests and resource loaders so both packages compile and
resolve bundled directories with zero TypeScript or import errors.

<!-- contract:changes -->

## Changes Description

### New Files

- `package.json` — npm package `inguard` with dual ESM/CJS subpath `exports` (`inguard/<pkg>`),
  nested `"types"` inside both `"import"` and `"require"`, `"files": ["dist", "schemas", "assets"]`,
  `"prepare": "npm run build"`, and dependencies `typescript` `7.0.2`, `ajv` `8.20.0`, `yaml`
  `2.9.1`.
- `tsconfig.base.json` — strict TypeScript compiler defaults targeting Node `>= 22`.
- `tsconfig.esm.json` — compiles `ts/src` to `dist/esm/` with `"module": "ES2022"`.
- `tsconfig.cjs.json` — compiles `ts/src` to `dist/cjs/` with `"module": "CommonJS"`.
- `ts/scripts/emit-pkg-markers.mjs` — emits `dist/esm/package.json`, `dist/cjs/package.json`,
  `dist/esm/_pkgRootShim.js` (`import.meta.url`), `dist/cjs/_pkgRootShim.js` (`__dirname`), and
  shared `dist/{esm,cjs}/_pkgRootShim.d.ts`.
- `ts/src/_pkgRoot.ts` — exports `resolvePackagePath(subdir)` backed by the emitted `_pkgRootShim`
  module.
- `ts/src/index.ts` — root TypeScript package entrypoint stub.
- `ts/src/.AGENTS.md` — module directory index for TypeScript sources.
- `schemas/.gitkeep` and `assets/.gitkeep` — empty resource directory placeholders populated in
  Tasks `001-02` and `001-03`.
- `pyproject.toml` — `hatchling` manifest (`packages = ["python/inguard"]`, `force-include` for
  `schemas/` and `assets/` into `inguard/_bundled/`, `sdist.include`, optional `sidecar` extra, and
  dependencies per [ARCHITECTURE.md](../ARCHITECTURE.md) §6.2).
- `python/inguard/__init__.py` — root Python package entrypoint stub.
- `python/inguard/_resources.py` — resolves `schemas/` and `assets/` from `importlib.resources`
  (`_bundled/`) with editable repo-root fallback via `get_resource_dir(name)`.
- `python/inguard/.AGENTS.md` — module directory index for Python sources.
- `ts/test/scaffold.test.mjs` — ESM and CJS import smoke test for root and `resolvePackagePath`.
- `python/tests/test_scaffold.py` — pytest import and `get_resource_dir` path resolution test.

### Changes in Existing Files

None (initial repository setup).

### Component Integration

All Stage 1 stub packages and Stage 2 implementations compile through these manifests and locate
bundled `schemas/` and `assets/` exclusively via `resolvePackagePath` (TS) and `get_resource_dir`
(Python).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Build TypeScript dual artifacts and import from both ESM and CJS.
   - Input Data: `npm run build` followed by `node --test ts/test/scaffold.test.mjs`.
   - Expected Result: `dist/esm/` and `dist/cjs/` emit with zero TypeScript errors (`TS1343`,
     `TS1479`); both `import` and `createRequire` resolve package root.

### Unit Tests

1. **TC-UNIT-01:** `resolvePackagePath` returns existing directory paths for `schemas` and
   `assets`.
   - Tested Function/Method: `ts/src/_pkgRoot.ts` (`resolvePackagePath`).
   - Input Data: `'schemas'`, `'assets'`.
   - Expected Result: Existing absolute directory paths inside package root.
2. **TC-UNIT-02:** `inguard._resources.get_resource_dir` locates `schemas` and `assets` in editable
   installs.
   - Tested Function/Method: `python/inguard/_resources.py` (`get_resource_dir`).
   - Input Data: `'schemas'`, `'assets'`.
   - Expected Result: Existing `Path` directories matching repository root.

### Regression Tests

- Run `npm run build && node --test ts/test/scaffold.test.mjs` and
  `pytest python/tests/test_scaffold.py`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `package.json`, `tsconfig.*.json`, `emit-pkg-markers.mjs`, and `pyproject.toml` exist with
  exact dual-runtime export and bundling rules from [ARCHITECTURE.md](../ARCHITECTURE.md) §3.3.
- [x] `npm run build` passes with zero `TS1343`/`TS1479` errors under `Node >= 22`.
- [x] Editable Python install (`pip install -e ".[dev]"`) passes `pytest` under `Python >= 3.12`.
- [x] Code complies with project standards.

## Notes

**Why `_pkgRootShim`.** Emitting target-specific `_pkgRootShim.js` files keeps `import.meta.url`
out of the CommonJS `tsc` compilation unit ⇒ avoids `TS1343` without overwriting `tsc` output.
Scope excludes Dockerfiles, CI workflows, and isolated tarball/wheel smoke scripts (Tasks `001-25`
and `001-26`).
