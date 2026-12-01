---
id: SEC-17
type: known-issue
status: fixed
opened_at: 2026-12-01
category: security
severity: LOW
slug: sec-17-ws-advisory-in-the-ci-only-promptfoo-harness
resolved_at: 2026-12-01
resolved_by: TASK 002 orchestrator fix on the task branch (eval/package.json override)
---
# SEC-17: ws advisory in the CI-only promptfoo harness

> **Resolved 2026-12-01.** `eval/package.json` overrides `ws` under `engine.io-client` to `^8.23.0`, so the
> nested `ws` 8.21.3 is gone and every `ws` in `eval/package-lock.json` resolves to the hoisted 8.23.1
> (already in the lock; published 2026-11-27). `npm audit --prefix eval --audit-level=high` reports 0
> vulnerabilities, `npm ls --package-lock-only` reports a valid tree, and no other lock entry changed.
> The override follows the existing nested-override pattern of that file (`mongodb`, `@opencode-ai/sdk`).
> Verified by CI run 46736856427 on `da3b894`: all jobs green, gate 6 included.

CI run 46735364300 on `6af1734` failed `gate 6 - dependency advisories` at `npm audit --prefix eval --audit-level=high`: advisory GHSA-37g9-w4hg-h9qr (`ws` >= 8.0.0 < 8.23.0, high, "Memory exhaustion DoS via unbounded automatic pong responses") matched `node_modules/engine.io-client/node_modules/ws` 8.21.3, reached through `promptfoo` 0.126.0 → `socket.io-client` → `engine.io-client` (which declares `ws: ~8.21.0`). The run on `3c818ab` a few hours earlier was green, so the advisory is new, not a change of ours.

Scope: `eval/` is the CI-only promptfoo harness (Task 001-22). It is not shipped to library consumers, and gate 7 runs promptfoo with `--network=none` behind the deny proxy. `npm audit fix --force` proposed a downgrade of `promptfoo` to 0.119.6 (a breaking change), so the fix pins the transitive dependency instead.
