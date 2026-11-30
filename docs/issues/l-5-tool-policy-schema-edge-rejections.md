---
id: L-5
type: known-issue
status: documented
opened_at: 2026-11-30
category: logic
severity: LOW
slug: l-5-tool-policy-schema-edge-rejections
---
# L-5: tool_policy schema edge rejections

Python rejects tuples in code-built policies; both runtimes reject `args_schema` properties literally named `$id`, `$ref`, `$schema` or `$dynamicRef`. `ajv.opts.unevaluated = false` relies on ajv 8.20 internals (ajv is pinned exactly).
