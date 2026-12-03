---
id: Q-10
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-10-sidecar-image-arm64-install-and-sigint-stop-not-exercised-in-ci
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-10: Sidecar image arm64 install and SIGINT stop not exercised in CI

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-2.6 and AC-2.7 passed.
>
> - AC-2.6, Task 002-24 (aarch64 hashes in the dev lock) and Task 002-30: gate 10 builds
>   `docker/sidecar.Dockerfile` natively on `ubuntu-24.04-arm`, installs the runtime lock and runs
>   `docker/test-sidecar-container.sh`. CI-only: run 46981773960 on `80a61a5`, the first gate 10
>   run, green.
> - AC-2.7, Task 002-29: the container smoke runs `docker stop`, asserts exit code 0 and a stop time
>   under the kill timeout. CI-only: run 46813891353 on `122e2f2`, gate 8 log `port 8080 run docker
>   stop exits 0 in 0s` and the same for port 9090; the same script runs on arm64 in gate 10 (run
>   46981773960).

Residual of Q-1. `gate 8 - sidecar container smoke` builds and runs the image on linux/amd64 only and never stops the container with its `STOPSIGNAL`. Two items remain verified only statically: (1) the runtime lockfile install on linux/arm64 (`docker buildx build --platform linux/arm64`, QEMU or an arm64 runner); (2) `STOPSIGNAL SIGINT` with Python as PID 1 — `docker stop` must end the sidecar with exit code 0 well before the kill timeout. Close after a CI job or a manual run on a Docker host covers both.
