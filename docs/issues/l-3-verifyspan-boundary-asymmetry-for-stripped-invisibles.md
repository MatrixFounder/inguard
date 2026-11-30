---
id: L-3
type: known-issue
status: by-design
opened_at: 2026-11-30
category: logic
severity: LOW
slug: l-3-verifyspan-boundary-asymmetry-for-stripped-invisibles
---
# L-3: verifySpan boundary asymmetry for stripped invisibles

`char_to` includes trailing stripped invisible characters while `char_from` excludes leading ones (follows the `toSrc` contract). With `formatChars=false`, Hangul fillers U+115F/U+1160/U+3164/U+FFA0 are letters for span tokenization.
