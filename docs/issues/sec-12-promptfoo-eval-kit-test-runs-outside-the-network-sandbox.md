---
id: SEC-12
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-12-promptfoo-eval-kit-test-runs-outside-the-network-sandbox
---
# SEC-12: promptfoo eval-kit test runs outside the network sandbox

Security audit L-1 (`docs/audit/security-001.md`), CWE-653. `ts/test/eval-kit.test.mjs` runs `eval/node_modules/.bin/promptfoo eval` on the host during `npm test` (CI gate 2 and local runs). It is protected only by the `PROMPTFOO_DISABLE_*` variables, the hash-verified telemetry patch and an `HTTP(S)_PROXY` pointing at a dead port; nothing logs or fails an outbound attempt. Only CI gate 7 runs promptfoo under `--network=none` behind the logging deny proxy. Data at risk: synthetic fixtures and runner metadata.
