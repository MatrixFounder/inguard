---
id: Q-5
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-5-unicode-divergence-list-covers-node-24-python-3-14-only
---
# Q-5: Unicode divergence list covers Node 24 / Python 3.14 only

`assets/unicode/divergent-codepoints.json` (185 code points) covers Node 24 (Unicode 17.0), Python 3.14 (Unicode 16.0) and a synthetic Python 3.12 table (the 3.14 table minus Unicode 15.1/16.0 assignments per DerivedAge-16.0.0). A real Python 3.12 dump could not be produced on the development machine (running a downloaded interpreter was not permitted). CI runs `unicode-divergence.mjs --check` with Python 3.12 and always uploads the Python dump; if it reports residual divergences (property changes of code points that existed in Unicode 15.0), merge the artifact with `--write --extra` and close this issue.
