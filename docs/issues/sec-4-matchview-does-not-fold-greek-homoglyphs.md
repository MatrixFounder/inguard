---
id: SEC-4
type: known-issue
status: by-design
opened_at: 2026-11-30
category: security
severity: SEV-4
slug: sec-4-matchview-does-not-fold-greek-homoglyphs
---
# SEC-4: matchView does not fold Greek homoglyphs

`matchView` folds Latin look-alikes into Cyrillic only in mixed tokens; Greek homoglyphs (`игнοрируй` with U+03BF) are not folded. English packs use a separate Cyrillic/digit-to-Latin folded view in the rules module. Greek folding would need a new confusables table in both runtimes.
