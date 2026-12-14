# 6. Technology Stack

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

Every dependency version below was verified against npm / PyPI on **2026-11-27**. Python rows
marked "tested 2026-11-30" record the versions the test suite ran on. `pyproject.toml` pins
`tokenizers` exactly (token counts depend on it, D-12) and bounds the other Python dependencies
to the tested minor version.

## 6.1. TypeScript Runtime (`inguard` npm)

| Component | Version (checked 2026-11-27) | Justification |
| --- | --- | --- |
| Node.js | `>= 22` LTS (verified on `24.22.1`) | Target runtime (D-9); native `node:test`, `fetch`, `crypto` |
| TypeScript (`tsc`) | `7.0.2` | Native dual ESM/CJS build via `tsconfig`; avoids deprecated `tsup` v9 |
| `ajv` (`ajv/dist/2020`) | `8.20.0` | Draft 2020-12 JSON Schema validation; dual ESM/CJS interop verified in CI |
| `yaml` | `2.9.1` | Zero-dependency YAML 1.2 parser for policies and ATR rule packs |

## 6.2. Python Runtime (`inguard` + `inguard[sidecar]`)

| Component | Version (checked 2026-11-27) | Justification |
| --- | --- | --- |
| Python | `>= 3.12` (D-9) | Modern typing, `asyncio`, `hashlib`, `secrets`, `importlib.resources` |
| `hatchling` (build) | `>= 1.25.0` | Bundles `python/inguard` plus the runtime `schemas/*.schema.json` files (listed one by one, archive left out) and root `assets/` via `force-include` |
| `jsonschema` | `4.26.0` | Draft 2020-12 validation matching TS `ajv` against `schemas/` |
| `PyYAML` | `6.0.4` | Safe YAML loading (`safe_load`) for policies and rule packs |
| `httpx` | `0.29.0` (tested 2026-11-30) | Async HTTP client with timeouts and `follow_redirects=False` |
| `certifi` | floor `>= 2026.10.18`; `2026.11.20` current (checked 2026-11-30) | Floor excludes the revoked `emSign ECC Root CA - G3` |
| `onnxruntime` (sidecar extra) | `1.32.0` (tested 2026-11-30) | CPU ONNX inference without PyTorch overhead |
| `tokenizers` (sidecar extra) | `0.23.3` (tested 2026-11-30), pinned exactly | Rust tokenizer matching Horizon/mmBERT probe baseline |
| `starlette` + `uvicorn` (sidecar extra) | `1.10.0` + `0.55.0` (tested 2026-11-30) | Minimal ASGI HTTP server with streaming body cap |
| `pytest` (dev) | `9.2.0`; bound `>=9.2.0,<9.3` | Unit, parity, synthetic ONNX, and opt-in mirror test runner |
| `pytest-asyncio` (dev) | `1.5.0` (checked 2026-11-30); bound `>=0.24.0,<1.6` | Async test support |
| `build` (dev) | `1.6.1` (checked 2026-11-30); bound `>=1.2.0,<1.7` | `python -m build` wheel and sdist smoke |

## 6.3. Evaluation and CI

| Component | Version (checked 2026-11-27) | Justification |
| --- | --- | --- |
| `promptfoo` (CI only) | `0.126.0` | Pinned per [report.md](../../reference/report.md) Q13; offline profile + network deny |
| `checkov` (CI only) | `3.4.7` (the lock); `3.4.8` to `3.4.14` require `asteval==1.0.6` (PyPI, checked 2026-12-03) | IaC scan; hash-locked in `ci/locks/checkov.lock` |
| `trivy` (CI only) | `0.76.2` (GitHub, 2026-11-05, checked 2026-11-30) | `trivy config` scan and image SBOM; see section 10.2 |
| `cosign` (CI only) | `3.1.6` (GitHub, 2026-11-25, checked 2026-11-30) | Verifies the sigstore bundle of the Trivy checksum file |
| `pip-audit` (CI only) | `2.10.1` (checked 2026-11-30) | Advisory gate; hash-locked in `ci/locks/pip-audit.lock` |
| GitHub runner `ubuntu-24.04-arm` | available for public repositories | Native arm64 container job; fallback is `buildx` + QEMU on `ubuntu-24.04` |
| Docker | `python:3.12-slim` base | Non-root container image for `inguard.sidecar` with explicit memory limit |

**Notes.**

- The `certifi` floor answers advisory GHSA-6q48-6c7w-9gw2 / PYSEC-2026-4320. `httpx` pulls
  `certifi`; pip resolves the floor in a consumer environment. pip's vendored copy is fixed by
  `scripts/requirements-pip.lock` (pip 26.3). The image carries `certifi==2026.11.20` from
  `docker/requirements-sidecar.lock`. The sidecar opens no outbound connection.
- `checkov` `3.4.13` and `3.4.14` were published on 2026-12-01. Like `3.4.8` to `3.4.12`, they
  require `asteval==1.0.6` (PyPI JSON API, read 2026-12-03). The lock keeps `3.4.7` and its
  closure (section 10.2). SEC-18 names the next triggers (TASK 003 R-05).
- Trivy releases `v0.69.4`, `v0.69.5`, `v0.69.6` are excluded: advisory GHSA-69fq-xp46-6x23,
  compromise of 2026-03-19 to 2026-03-22. `trivy-action` and `setup-trivy` are not used.
- The arm64 runner label `ubuntu-24.04-arm` needs a public repository (the repository is public, verified with `gh repo view` on 2026-11-30). The
  fallback is `buildx` + QEMU on `ubuntu-24.04`.

## 6.4. Database and Frontend

- **Database:** None. `inguard` is a stateless library; consumers own audit and policy persistence.
- **Frontend:** None. `inguard` documents the `rehype-harden >= 1.1.9` recipe for web consumers
  and provides server-side `checkOutput`, `decideOutput`, and `sanitizeMarkdownText`.

## 6.5. Research Tooling (TASK 003, not shipped)

| Component | Version (checked 2026-12-03) | Justification |
| --- | --- | --- |
| decision-models-playground | commit `4f88868` | Runs the decision-model engines and stores per-item answers (AD-15) |
| OpenRouter decisions API | alpha, `POST /api/alpha/decisions` | Cloud engines `or-jev-1.14`, `or-d1.1`, `or-d1-latest`, `or-clef`, `or-clef-flash` (TASK 003 D-20); ZDR on |
| `LiquidAI/d1-2B-MLX-8bit` | local Hugging Face cache, arm64 macOS | Local engine `mlx-d1-2b`; LFM Open License v1.0 |
| `deepset/prompt-injections` | revision `4f61ecb038e9c3fb77e21034b22511b523772cdd`, `apache-2.0` | Public labelled set, source (c) |
| Horizon classifier | revision `678a931`, TASK 002 D-7 digests | Baseline, served by a local `inguard.sidecar`. The spike keeps this revision; the sidecar default is `ada120c` (AD-19, AD-21) |
