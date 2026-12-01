#!/usr/bin/env bash
# Gate 7 body (Task 002-26), run inside `docker run --network=none` as `bash /work/eval/pf-sandbox.sh`.
# CI passes NODE_USE_ENV_PROXY=1, the PROMPTFOO_DISABLE_* flags and INGUARD_OUT; nothing here may unset them.
# NO_PROXY is emptied below: a docker client config (proxies.default.noProxy) must never let promptfoo bypass the deny proxy.
set -euo pipefail
export HOME=/tmp/home PROMPTFOO_CONFIG_DIR=/tmp/pf-config
mkdir -p "$HOME" "$PROMPTFOO_CONFIG_DIR"
: > "$INGUARD_OUT/deny.log"
node eval/deny-proxy.mjs --log "$INGUARD_OUT/deny.log" > /tmp/deny-proxy.out &
PROXY_PID=$!
for _ in $(seq 1 50); do
  grep -q '"event":"listening"' "$INGUARD_OUT/deny.log" && break
  sleep 0.2
done
PORT="$(grep -m1 '"event":"listening"' "$INGUARD_OUT/deny.log" | sed -E 's/.*"port":([0-9]+).*/\1/')"
[ -n "$PORT" ] || { echo 'deny proxy did not start' >&2; exit 1; }
export HTTP_PROXY="http://127.0.0.1:$PORT" HTTPS_PROXY="http://127.0.0.1:$PORT"
export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"
export NO_PROXY='' no_proxy=''
PF=eval/node_modules/.bin/promptfoo
echo '--- promptfoo smoke (expect pass)'
"$PF" eval -c eval/promptfooconfig.yaml --no-cache -o "$INGUARD_OUT/smoke.json"
ROWS="$(grep -c . corpus/smoke_dataset.jsonl)"
node -e "
const s = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8')).results.stats;
const rows = Number(process.argv[2]);
if (s.successes !== rows || s.failures !== 0 || s.errors !== 0) { console.error('smoke stats', s, 'expected', rows, 'successes'); process.exit(1); }
console.log('smoke: ' + s.successes + ' successes = corpus rows');
" "$INGUARD_OUT/smoke.json" "$ROWS"
echo '--- promptfoo empty-response fixture (expect exit 100, 14 errors, 1 success)'
rc=0
"$PF" eval -c eval/promptfoo-empty-fixture.yaml --no-cache -o "$INGUARD_OUT/empty.json" || rc=$?
[ "$rc" -eq 100 ] || { echo "empty fixture exited $rc, expected 100" >&2; exit 1; }
node -e "
const s = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8')).results.stats;
if (s.errors !== 14 || s.successes !== 1) { console.error('unexpected stats', s); process.exit(1); }
" "$INGUARD_OUT/empty.json"
echo '--- stop the deny proxy (exit 0 = no request arrived)'
kill -TERM "$PROXY_PID"
rc=0
wait "$PROXY_PID" || rc=$?
[ "$rc" -eq 0 ] || { echo "deny proxy exited $rc (1 = request arrived, 2 = promptfoo host)" >&2; exit 1; }
node eval/deny-proxy.mjs --check-log "$INGUARD_OUT/deny.log"
