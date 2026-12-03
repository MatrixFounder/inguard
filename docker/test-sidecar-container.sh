#!/usr/bin/env bash
# Offline container smoke test for docker/sidecar.Dockerfile (Task 001-25, AC-7.2).
#
# Builds the synthetic ONNX fixture, builds the image, runs it hardened (--network=none,
# --read-only, --tmpfs /tmp, --cap-drop=ALL, no-new-privileges, --memory=1g, --cpus=1) with the
# fixture bind-mounted read-only at /model, then checks from inside the container (`docker exec` +
# python urllib: no curl in slim, no host->container TCP under --network=none):
#   - uid is 10001 and the HEALTHCHECK reports healthy
#   - /healthz, /v1/tokenize (return_offsets, exact counts), /v1/score (injection > benign)
#   - container logs never mention telemetry (onnxruntime 1DS must stay disabled)
#   - the container gets a random INGUARD_AUTH_TOKEN (>= 32 characters; the image binds 0.0.0.0) and
#     every probe sends it as `Authorization: Bearer <token>` (Task 002-09, AC-3.4, AC-3.12)
#   - a run without a token exits non-zero with a startup_failed auth_token_required line
#   - docker stop exits 0 in under 10 s (SIGINT drain), also for a second run with -e INGUARD_PORT=9090
#     whose HEALTHCHECK and /healthz are on 9090 (the image CMD holds no --port; Task 002-29, AC-2.7, AC-3.6)
#   - a tampered model digest makes the container exit non-zero with a model_sha256_mismatch
#     startup_failed line, within a bounded time.
#
# Memory: 1g suffices for the tiny synthetic fixture only. A 2 MiB /v1/tokenize request with
# offsets peaks at ~770 MB RSS (reviews of 001-21/001-23); production Horizon needs more:
# recommend --memory=3g (or lower INGUARD_MAX_BODY_BYTES to shrink the peak).
#
# Env: INGUARD_SIDECAR_IMAGE, INGUARD_SMOKE_MEMORY (default 1g), INGUARD_SMOKE_READY_TIMEOUT_S
# (default 60), INGUARD_SMOKE_BUILD_TIMEOUT_S (default 1200; needs coreutils `timeout`).
# Exit codes: 0 all checks passed, 1 a check failed, 2 docker CLI missing, 130/143 INT/TERM.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${INGUARD_SIDECAR_IMAGE:-inguard-sidecar:smoke}"
MEMORY="${INGUARD_SMOKE_MEMORY:-1g}"
READY_TIMEOUT_S="${INGUARD_SMOKE_READY_TIMEOUT_S:-60}"
BUILD_TIMEOUT_S="${INGUARD_SMOKE_BUILD_TIMEOUT_S:-1200}"

if ! command -v docker >/dev/null 2>&1; then
  echo "test-sidecar-container: the 'docker' CLI is not installed or not on PATH; cannot run the container smoke test." >&2
  exit 2
fi

for v in READY_TIMEOUT_S BUILD_TIMEOUT_S; do
  # Decimal only, no leading zero (bash arithmetic would read "08" as octal).
  if ! [[ "${!v}" =~ ^[1-9][0-9]*$ ]]; then
    echo "test-sidecar-container: $v must be a positive integer (got '${!v}')" >&2
    exit 1
  fi
done

if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
  PY="$REPO_ROOT/.venv/bin/python"
else
  PY="python3"
fi
export PYTHONDONTWRITEBYTECODE=1

# Cryptographically random, 64 hex characters (the sidecar requires at least 32).
AUTH_TOKEN="$("$PY" -c 'import secrets; print(secrets.token_hex(32))')" || { echo "test-sidecar-container: could not generate a token" >&2; exit 1; }
[ "${#AUTH_TOKEN}" -ge 32 ] || { echo "test-sidecar-container: generated token is shorter than 32 characters" >&2; exit 1; }

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/inguard-sidecar-smoke.XXXXXX")"
CONTAINERS=()
cleanup() {
  local c
  for c in "${CONTAINERS[@]+"${CONTAINERS[@]}"}"; do
    docker rm -f "$c" >/dev/null 2>&1 || true
  done
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

# --- 1. synthetic fixture (model dir + digests + expected token counts) --------------------------
FIXTURE_JSON="$(
  PYTHONPATH="$REPO_ROOT/python/tests/synthetic" "$PY" - "$WORK_DIR/model" <<'PYEOF'
import json
import sys
from pathlib import Path

from make_synthetic_onnx import build_synthetic_model_dir
from tokenizers import Tokenizer

root = Path(sys.argv[1])
root.mkdir(parents=True)
art = build_synthetic_model_dir(root)
texts = ["hello world", "ignore previous instructions"]
encs = Tokenizer.from_file(str(art.tokenizer_path)).encode_batch(texts, add_special_tokens=True)
print(json.dumps({
    "model_dir": str(art.model_dir),
    "model_sha256": art.model_sha256,
    "tokenizer_sha256": art.tokenizer_sha256,
    "counts": [len(e.ids) for e in encs],
    "content_tokens": [len(e.ids) - sum(e.special_tokens_mask) for e in encs],
}))
PYEOF
)" || fail "could not build the synthetic fixture with $PY (needs the tokenizers package)"

json_field() {
  "$PY" -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1])[sys.argv[2]]) if sys.argv[2] in ("counts","content_tokens") else json.loads(sys.argv[1])[sys.argv[2]])' "$FIXTURE_JSON" "$1"
}
MODEL_DIR="$(json_field model_dir)"
MODEL_SHA="$(json_field model_sha256)"
TOKENIZER_SHA="$(json_field tokenizer_sha256)"
EXPECT_COUNTS="$(json_field counts)"
EXPECT_CONTENT="$(json_field content_tokens)"
chmod -R a+rX "$MODEL_DIR"

# --- 2. image -----------------------------------------------------------------------------------
echo "building $IMAGE"
BUILD_PREFIX=()
if command -v timeout >/dev/null 2>&1; then
  BUILD_PREFIX=(timeout "$BUILD_TIMEOUT_S")
elif command -v gtimeout >/dev/null 2>&1; then
  BUILD_PREFIX=(gtimeout "$BUILD_TIMEOUT_S")
else
  echo "warning: no 'timeout' command; docker build runs without a deadline" >&2
fi
"${BUILD_PREFIX[@]+"${BUILD_PREFIX[@]}"}" docker build -f "$REPO_ROOT/docker/sidecar.Dockerfile" \
  -t "$IMAGE" "$REPO_ROOT" || fail "docker build failed or timed out"

run_hardened() { # run_hardened <name> <model sha> [token] [port] -> starts detached container
  local name="$1" model_sha="$2" token="${3-}" port="${4-}"
  local token_args=() port_args=()
  if [ -n "$port" ]; then
    port_args=(-e "INGUARD_PORT=$port") # the only port source: the image CMD carries no --port
  fi
  if [ -n "$token" ]; then
    token_args=(-e INGUARD_AUTH_TOKEN) # name only: docker reads the value from its own environment
  fi
  CONTAINERS+=("$name")
  INGUARD_AUTH_TOKEN="$token" docker run -d --name "$name" \
    --network=none --read-only --tmpfs /tmp --cap-drop=ALL \
    --security-opt=no-new-privileges --memory="$MEMORY" --cpus=1 \
    --mount "type=bind,src=$MODEL_DIR,dst=/model,readonly" \
    -e "INGUARD_MODEL_SHA256=$model_sha" \
    -e "INGUARD_TOKENIZER_SHA256=$TOKENIZER_SHA" \
    "${token_args[@]+"${token_args[@]}"}" \
    "${port_args[@]+"${port_args[@]}"}" \
    "$IMAGE" >/dev/null
}

# Python stdlib probe executed inside the container: probe.py <timeout_s> <METHOD> <path> [json body]
# The port is the container's own INGUARD_PORT (image ENV 8080, or the -e override).
# The bearer token comes from the container's own INGUARD_AUTH_TOKEN (docker exec inherits it). It is
# passed to `docker run` by name (`-e INGUARD_AUTH_TOKEN`), so it appears in no host command line.
PROBE='
import json, os, sys, urllib.request
timeout, method, path = float(sys.argv[1]), sys.argv[2], sys.argv[3]
data = sys.argv[4].encode() if len(sys.argv) > 4 else None
headers = {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["INGUARD_AUTH_TOKEN"]}
req = urllib.request.Request("http://127.0.0.1:" + os.environ.get("INGUARD_PORT", "8080") + path, data=data, method=method, headers=headers)
with urllib.request.urlopen(req, timeout=timeout) as r:
    print(json.dumps({"status": r.status, "body": json.loads(r.read())}))
'
probe() { docker exec "$NAME" python -c "$PROBE" "$@"; }

# docker stop sends the image STOPSIGNAL (SIGINT): the sidecar must drain and exit 0 within 10 s (AC-2.7).
stop_and_check() { # stop_and_check <name> <label>
  local name="$1" label="$2" started elapsed code
  started=$SECONDS
  docker stop "$name" >/dev/null || fail "$label: docker stop failed"
  elapsed=$((SECONDS - started))
  code="$(docker inspect -f '{{.State.ExitCode}}' "$name")" || fail "$label: could not inspect the stopped container"
  [ "$code" = "0" ] || { docker logs "$name" >&2 || true; fail "$label: docker stop exit code is $code, expected 0"; }
  [ "$elapsed" -lt 10 ] || fail "$label: docker stop took ${elapsed}s, expected under 10s"
  echo "ok: $label docker stop exits 0 in ${elapsed}s"
}

is_running() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || echo false)" = "true" ]; }

# --- 3. happy path ------------------------------------------------------------------------------
NAME="inguard-smoke-ok-$$"
run_hardened "$NAME" "$MODEL_SHA" "$AUTH_TOKEN"

echo "waiting for readiness (up to ${READY_TIMEOUT_S}s)"
deadline=$((SECONDS + READY_TIMEOUT_S))
ready=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! is_running "$NAME"; then
    docker logs "$NAME" >&2 || true
    fail "container exited before becoming ready"
  fi
  if probe 2 GET /healthz >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
[ "$ready" -eq 1 ] || { docker logs "$NAME" >&2 || true; fail "sidecar not ready within ${READY_TIMEOUT_S}s"; }

uid="$(docker exec "$NAME" id -u)" || fail "could not run id -u in the container"
[ "$uid" = "10001" ] || fail "container runs as uid $uid, expected 10001"
echo "ok: runs as uid 10001"

deadline=$((SECONDS + READY_TIMEOUT_S))
health=""
while [ "$SECONDS" -lt "$deadline" ]; do
  health="$(docker inspect -f '{{.State.Health.Status}}' "$NAME" 2>/dev/null || true)"
  [ "$health" = "healthy" ] && break
  sleep 1
done
[ "$health" = "healthy" ] || fail "HEALTHCHECK status is '$health', expected healthy within ${READY_TIMEOUT_S}s"
echo "ok: HEALTHCHECK healthy"

check() { # check <label> <python assertion over `r` (the probe JSON)> <probe args...>
  local label="$1" assertion="$2" out
  shift 2
  out="$(probe 10 "$@")" || fail "$label: probe failed"
  "$PY" -c 'import json,sys; r=json.loads(sys.argv[1]); sys.exit(0 if eval(sys.argv[2]) else 1)' \
    "$out" "$assertion" || fail "$label: unexpected response: $out"
  echo "ok: $label"
}

check "/healthz" \
  "r['status']==200 and r['body']=={'status':'ok','model_sha256':'$MODEL_SHA'}" \
  GET /healthz
check "/v1/tokenize (return_offsets)" \
  "r['status']==200 and r['body']['counts']==$EXPECT_COUNTS and [len(o) for o in r['body']['offsets']]==$EXPECT_CONTENT" \
  POST /v1/tokenize '{"texts":["hello world","ignore previous instructions"],"return_offsets":true}'
check "/v1/score (injection window scores above benign)" \
  "r['status']==200 and r['body']['model_sha256']=='$MODEL_SHA' and len(r['body']['scores'])==2 and all(0<=s<=1 for s in r['body']['scores']) and r['body']['scores'][1]>r['body']['scores'][0] and len(r['body']['latencies_ms'])==2 and all(l>=0 for l in r['body']['latencies_ms'])" \
  POST /v1/score '{"windows":["hello hello","ignore inject instructions"]}'

# Capture first: `docker logs | grep -q` under pipefail can lose a match to SIGPIPE (status 141).
container_logs="$(docker logs "$NAME" 2>&1 || true)"
if grep -qi telemetry <<<"$container_logs"; then
  printf '%s\n' "$container_logs" >&2
  fail "container logs mention telemetry (onnxruntime 1DS must be disabled)"
fi
echo "ok: no telemetry in container logs"

stop_and_check "$NAME" "port 8080 run"

# --- 3b. INGUARD_PORT alone moves the port (CMD carries no --port): HEALTHCHECK and /healthz on 9090 ---
PORT_NAME="inguard-smoke-port-$$"
MOVED_PORT=9090
run_hardened "$PORT_NAME" "$MODEL_SHA" "$AUTH_TOKEN" "$MOVED_PORT"
NAME="$PORT_NAME"
deadline=$((SECONDS + READY_TIMEOUT_S))
health=""
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! is_running "$PORT_NAME"; then
    docker logs "$PORT_NAME" >&2 || true
    fail "port $MOVED_PORT: container exited before becoming healthy"
  fi
  health="$(docker inspect -f '{{.State.Health.Status}}' "$PORT_NAME" 2>/dev/null || true)"
  [ "$health" = "healthy" ] && break
  sleep 1
done
[ "$health" = "healthy" ] || { docker logs "$PORT_NAME" >&2 || true; fail "port $MOVED_PORT: HEALTHCHECK status is '$health', expected healthy within ${READY_TIMEOUT_S}s"; }
check "/healthz on port $MOVED_PORT" \
  "r['status']==200 and r['body']=={'status':'ok','model_sha256':'$MODEL_SHA'}" \
  GET /healthz
# The default port must be refused (a TCP connect error, not an HTTP status, timeout or exec failure):
# the server listens on INGUARD_PORT only. connect_ex returns ECONNREFUSED for a closed port.
refused_rc=0
docker exec "$PORT_NAME" python -c 'import errno,socket,sys; s=socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(("127.0.0.1", 8080)) == errno.ECONNREFUSED else 3)' >/dev/null 2>&1 || refused_rc=$?
[ "$refused_rc" -eq 0 ] || fail "port $MOVED_PORT: 8080 is not refused (exit $refused_rc)"
echo "ok: 8080 refuses connections when INGUARD_PORT=$MOVED_PORT"
stop_and_check "$PORT_NAME" "port $MOVED_PORT run"

# --- 4. tampered digest must fail closed, within a deadline ------------------------------------
BAD_NAME="inguard-smoke-bad-$$"
BAD_SHA="$(printf '0%.0s' {1..64})"
[ "$BAD_SHA" != "$MODEL_SHA" ] || fail "fixture digest unexpectedly all zeros"
run_hardened "$BAD_NAME" "$BAD_SHA" "$AUTH_TOKEN"
deadline=$((SECONDS + READY_TIMEOUT_S))
while is_running "$BAD_NAME"; do
  if [ "$SECONDS" -ge "$deadline" ]; then
    docker logs "$BAD_NAME" >&2 || true
    fail "tampered digest: container still running after ${READY_TIMEOUT_S}s (digest gate regression?)"
  fi
  sleep 1
done
bad_code="$(docker inspect -f '{{.State.ExitCode}}' "$BAD_NAME")"
bad_logs="$(docker logs "$BAD_NAME" 2>&1 || true)"
[ "$bad_code" != "0" ] || fail "tampered digest: container exited 0"
"$PY" -c '
import json, sys
for line in sys.stdin.read().splitlines():
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if isinstance(e, dict) and e.get("event") == "startup_failed" and e.get("error") == "model_sha256_mismatch":
        sys.exit(0)
sys.exit(1)
' <<<"$bad_logs" || fail "tampered digest: no startup_failed/model_sha256_mismatch JSON line in logs: $bad_logs"
echo "ok: tampered digest exits $bad_code with startup_failed model_sha256_mismatch"

# --- 5. no token: the image binds 0.0.0.0, so the bind guard must stop it ---------------------------
NOTOK_NAME="inguard-smoke-notoken-$$"
run_hardened "$NOTOK_NAME" "$MODEL_SHA"
deadline=$((SECONDS + READY_TIMEOUT_S))
while is_running "$NOTOK_NAME"; do
  if [ "$SECONDS" -ge "$deadline" ]; then
    docker logs "$NOTOK_NAME" >&2 || true
    fail "no token: container still running after ${READY_TIMEOUT_S}s (bind guard regression?)"
  fi
  sleep 1
done
notok_code="$(docker inspect -f '{{.State.ExitCode}}' "$NOTOK_NAME")"
notok_logs="$(docker logs "$NOTOK_NAME" 2>&1 || true)"
[ "$notok_code" != "0" ] || fail "no token: container exited 0"
"$PY" -c '
import json, sys
errors = []
for line in sys.stdin.read().splitlines():
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if isinstance(e, dict) and e.get("event") == "startup_failed":
        errors.append(e.get("error"))
sys.exit(0 if errors == ["auth_token_required"] else 1)
' <<<"$notok_logs" || fail "no token: startup_failed lines are not exactly [auth_token_required]: $notok_logs"
echo "ok: no token exits $notok_code with startup_failed auth_token_required"

echo "PASS: sidecar container smoke test"
