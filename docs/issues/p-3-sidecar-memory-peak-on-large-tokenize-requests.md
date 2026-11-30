---
id: P-3
type: known-issue
status: documented
opened_at: 2026-11-30
category: performance
severity: SEV-3
slug: p-3-sidecar-memory-peak-on-large-tokenize-requests
---
# P-3: Sidecar memory peak on large tokenize requests

A 2 MiB `/v1/tokenize` request with offsets peaks at about 770 MB RSS. Run the Horizon sidecar with `--memory=3g` (1 GiB is enough for the synthetic fixture) or lower `INGUARD_MAX_BODY_BYTES`.
