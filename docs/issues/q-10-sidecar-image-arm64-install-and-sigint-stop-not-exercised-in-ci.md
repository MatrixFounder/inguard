---
id: Q-10
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-10-sidecar-image-arm64-install-and-sigint-stop-not-exercised-in-ci
---
# Q-10: Sidecar image arm64 install and SIGINT stop not exercised in CI

Residual of Q-1. `gate 8 - sidecar container smoke` builds and runs the image on linux/amd64 only and never stops the container with its `STOPSIGNAL`. Two items remain verified only statically: (1) the runtime lockfile install on linux/arm64 (`docker buildx build --platform linux/arm64`, QEMU or an arm64 runner); (2) `STOPSIGNAL SIGINT` with Python as PID 1 — `docker stop` must end the sidecar with exit code 0 well before the kill timeout. Close after a CI job or a manual run on a Docker host covers both.
