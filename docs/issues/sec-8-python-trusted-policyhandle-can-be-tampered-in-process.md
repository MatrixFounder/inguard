---
id: SEC-8
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-8-python-trusted-policyhandle-can-be-tampered-in-process
---
# SEC-8: Python trusted PolicyHandle can be tampered in-process

A handle created by `load_policy` keeps its trust after `object.__setattr__` changes its fields, so resolution returns the tampered digest. Requires in-process code. Hardening: resolve from (doc, sha) copies stored in the trusted registry. `copy.deepcopy`/`pickle` of a handle raise TypeError.
