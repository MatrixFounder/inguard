---
id: L-10
type: known-issue
status: fixed
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-10-node-22-leaves-caret-raw-in-url-paths
resolved_at: 2026-11-30
resolved_by: commit d6e9d51 (CI run 46477045942)
---
# L-10: Node 22 leaves ^ raw in URL paths

> **Resolved 2026-11-30.** `ts/src/output/index.ts` encodes `^` as `%5E` in the parsed pathname after `new URL(...)`. `gate 2 - typescript (node 22)` passed in CI run 46477045942.

The WHATWG URL path percent-encode set includes `^`. Node 24 (Ada) and the Python port (`quote(..., safe=_WHATWG_PATH_SAFE)`) encode `^` in a path as `%5E`; Node 22.23.5 leaves it raw. An allowlist prefix `https://example.com/docs/^` therefore did not match `https://example.com/docs/%5E/a` on Node 22, and the TS output gate emitted `output:url` where Python and Node 24 emitted nothing (output.test.mjs "caret ^ path matches %5E"). The parity gate runs on Node 24 only and did not detect it.
