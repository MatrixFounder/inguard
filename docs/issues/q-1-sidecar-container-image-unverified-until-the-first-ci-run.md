---
id: Q-1
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-3
slug: q-1-sidecar-container-image-unverified-until-the-first-ci-run
---
# Q-1: Sidecar container image unverified until the first CI run

Docker is not available on the development machine, so these were verified only statically or via a docker CLI shim: `.dockerignore` allowlist under BuildKit; build-lock install on python:3.12; runtime lockfile install on linux/amd64 and arm64; pip uninstall in the final stage; `groupadd`/`useradd` on trixie-slim and uid 10001; HEALTHCHECK reaching healthy; behaviour under `--read-only`/`--tmpfs`/`--cap-drop=ALL`/`no-new-privileges`/`--memory`/`--cpus`; `STOPSIGNAL SIGINT` with Python as PID 1; Linux onnxruntime honouring `ORT_DISABLE_TELEMETRY`; deny-proxy upgrade handling on Node 22; coreutils `timeout` on CI; the offline promptfoo run inside `docker run --network=none`. Close after the first green CI run.
