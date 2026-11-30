---
id: Q-1
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: SEV-3
slug: q-1-sidecar-container-image-unverified-until-the-first-ci-run
resolved_at: 2026-11-30
resolved_by: CI run 46477045942 (commit d6e9d51)
---
# Q-1: Sidecar container image unverified until the first CI run

> **Resolved 2026-11-30.** CI run 46477045942 passed `gate 8 - sidecar container smoke` (BuildKit build with the `.dockerignore` allowlist, build-lock and runtime-lock install on python:3.12 linux/amd64, uid 10001, HEALTHCHECK healthy under `--network=none --read-only --tmpfs /tmp --cap-drop=ALL no-new-privileges --memory=1g --cpus=1`, no telemetry in container logs, tampered digest exits non-zero, coreutils `timeout` on the build), `gate 7 - offline promptfoo (network=none)` and the deny-proxy tests in `gate 2 - typescript (node 22)`. Not exercised by CI: the linux/arm64 lockfile install and `STOPSIGNAL SIGINT` graceful stop with Python as PID 1; moved to Q-10.

Docker is not available on the development machine, so these were verified only statically or via a docker CLI shim: `.dockerignore` allowlist under BuildKit; build-lock install on python:3.12; runtime lockfile install on linux/amd64 and arm64; pip uninstall in the final stage; `groupadd`/`useradd` on trixie-slim and uid 10001; HEALTHCHECK reaching healthy; behaviour under `--read-only`/`--tmpfs`/`--cap-drop=ALL`/`no-new-privileges`/`--memory`/`--cpus`; `STOPSIGNAL SIGINT` with Python as PID 1; Linux onnxruntime honouring `ORT_DISABLE_TELEMETRY`; deny-proxy upgrade handling on Node 22; coreutils `timeout` on CI; the offline promptfoo run inside `docker run --network=none`. Close after the first green CI run.
