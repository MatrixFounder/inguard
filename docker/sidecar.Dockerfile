# Hardened classifier sidecar image (Task 001-25, UC-7 / AC-7.2).
# Build from the repo root:  docker build -f docker/sidecar.Dockerfile -t inguard-sidecar .
# Model weights are NOT in the image: mount a read-only model dir at /model and set
# INGUARD_MODEL_SHA256 (and INGUARD_TOKENIZER_SHA256). See docker/.AGENTS.md.
#
# No `# syntax=` frontend line on purpose: an unpinned frontend image is an unpinned supply-chain input.
#
# Supply chain: base pinned by digest; build tools (build, hatchling + closure) and ALL runtime
# dependencies come from hash-locked files (docker/generate-locks.py) installed with
# --require-hashes --only-binary=:all:; only the inguard wheel built in this image is installed
# with --no-deps.
#
# Base digest: manifest-list digest of python:3.12-slim resolved from Docker Hub on 2026-11-30.
# Refresh in CI (Task 001-26) with:
#   curl -sI -H "Authorization: Bearer <pull token>" \
#     -H "Accept: application/vnd.oci.image.index.v1+json" \
#     https://registry-1.docker.io/v2/library/python/manifests/3.12-slim | grep -i docker-content-digest
# checkov:skip=CKV_DOCKER_7:FROM uses ARG PYTHON_IMAGE (next line), pinned by sha256 digest; checkov reads FROM before ARG substitution
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# ---------------------------------------------------------------- builder
FROM ${PYTHON_IMAGE} AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /src
COPY docker/requirements-build.lock /tmp/requirements-build.lock
RUN pip install --require-hashes --only-binary=:all: -r /tmp/requirements-build.lock
# Only the files hatch needs (pyproject force-includes the runtime schemas/*.schema.json files and assets/).
COPY pyproject.toml ./
COPY python/inguard ./python/inguard
COPY schemas ./schemas
COPY assets ./assets
# Wheel goes to /dist inside the image (never the repo's dist/, which is the TS output dir).
# --no-isolation: the locked toolchain above is the only build environment.
RUN python -m build --wheel --no-isolation --outdir /dist .

# ---------------------------------------------------------------- final
FROM ${PYTHON_IMAGE}
LABEL org.opencontainers.image.title="inguard-sidecar" \
      org.opencontainers.image.description="inguard ONNX classifier sidecar (offline, no model weights)" \
      org.opencontainers.image.licenses="Proprietary" \
      org.opencontainers.image.base.name="docker.io/library/python:3.12-slim"
# INGUARD_PORT is the single port source: the server reads it (`resolve_port`, no `--port` in CMD)
# and the HEALTHCHECK reads it, so `-e INGUARD_PORT=9090` moves both.
ENV HF_HUB_OFFLINE=1 \
    ORT_DISABLE_TELEMETRY=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    INGUARD_PORT=8080
COPY docker/requirements-sidecar.lock /tmp/requirements-sidecar.lock
COPY --from=builder /dist/inguard-*.whl /wheels/
# 1) locked, hash-verified runtime deps; 2) the inguard wheel alone; 3) drop installers and the
# wheel; 4) dedicated non-root user.
RUN pip install --require-hashes --only-binary=:all: -r /tmp/requirements-sidecar.lock \
    && pip install --no-deps --no-index /wheels/inguard-*.whl \
    && rm -rf /wheels /tmp/requirements-sidecar.lock /root/.cache \
    && python -m pip uninstall -y pip setuptools wheel \
    && groupadd --system --gid 10001 inguard \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin inguard
# Fixed uid/gid 10001 (set above). Orchestrators enforcing runAsNonRoot should also set runAsUser: 10001.
USER inguard
WORKDIR /
EXPOSE 8080
# uvicorn handles SIGINT as a graceful shutdown.
STOPSIGNAL SIGINT
# Exec-form healthcheck (no curl in slim); /healthz is unauthenticated.
HEALTHCHECK --interval=5s --timeout=3s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import os,sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('INGUARD_PORT', '8080') + '/healthz', timeout=2).status == 200 else 1)"]
ENTRYPOINT ["python", "-m", "inguard.sidecar"]
CMD ["--model-dir", "/model", "--host", "0.0.0.0"]
