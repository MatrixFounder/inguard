---
id: SEC-6
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: SEV-4
slug: sec-6-secrets-short-trailing-pem-line-and-short-masked-remainders
---
# SEC-6: Secrets: short trailing PEM line and short masked remainders

An unclosed PEM block leaves a final base64 line shorter than 16 characters in the output (the PEM rule extends only over runs of >= 16 characters). A partly masked key whose visible remainder is shorter than the kind's minimum body length counts as masked (e.g. `AIza` + 31 real characters + `xxxx`), per ARCHITECTURE C-7.
