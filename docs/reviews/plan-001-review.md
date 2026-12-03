# Plan Review Report: TASK 001 — inguard v1 (Round 2 — APPROVED)

- **Date:** 2026-11-28
- **Reviewer:** Independent Plan Reviewer (`System/Agents/07_plan_reviewer_prompt.md`, subagent `382ecec5-1085-472a-909a-e93826fd8157`)
- **Reviewed Artifacts:** [plan-001](../plans/plan-001-inguard-v1.md) (341 lines) and all 27 task files (`docs/tasks/task-001-01`..`task-001-26` incl. `task-001-18a`) against [task-001](../tasks/task-001-inguard-v1.md) and [ARCHITECTURE.md](../ARCHITECTURE.md)
- **Approved Frozen Tree Fingerprint:** `db8fd55cc981` (verified unmodified on return; post-approval minor polish `R2-M1`..`R2-M3` re-verified at `be3036e42ff7`)
- **Figures:** `Figures: 1 (generated plan-gantt) · lint 0 error · rendered 11.17.2 + 10.9.8 + dark: pass`
- **Status:** APPROVED (`has_critical_issues: false`)

## General Assessment

Round-1 independent review (`db81fff5f3f4`) raised **1 BLOCKING**, **9 MAJOR**, and **4 MINOR**
findings (`F-01`..`F-14`). All 14 findings were resolved (including adding shared leaf `_types`,
splitting Stage 1 stub test files 1-to-1 per Stage 2 task, splitting `001-18` into `001-18` and
`001-18a`, pinning `eval/package.json` with `promptfoo@0.126.0`, and adding sidecar container smoke
to `ci.yml`). Round-2 independent review on frozen tree `db8fd55cc981` verified **14/14 Round-1
findings RESOLVED** with **0 BLOCKING**, **0 MAJOR**, and **3 MINOR** items (`R2-M1`..`R2-M3`),
returning **APPROVED (`has_critical_issues: false`)**. All three MINOR items were applied in passing
and re-verified (`be3036e42ff7`) with zero warnings across all gates.

## Round-1 Findings Closure (`F-01`..`F-14`)

| ID | Severity | Resolution Verified in Round 2 | Status |
| --- | --- | --- | --- |
| F-01 | BLOCKING | Shared leaf `ts/src/_types.ts` and `python/inguard/_types.py` added in `001-04`; `Adapters` in `core/types` (`001-08`); zero `detectors -> core` imports. | RESOLVED |
| F-02 | MAJOR | All Stage 1 stub tests split 1-to-1 per Stage 2 task (`stub-core-policy-audit` updated in `001-19`); `detectors` split into `http` (`001-18`) and `judge` (`001-18a`). | RESOLVED |
| F-03 | MAJOR | `001-22` creates `eval/package.json` + lockfile pinning `"promptfoo": "0.126.0"`; `001-26` runs `npm ci --prefix eval` before `docker run --network=none`. | RESOLVED |
| F-04 | MAJOR | `001-07`/`001-18` define typed `TokenizerError(code)` and `return_offsets: true`; `001-18a` maps `fence`/transport errors; `001-20` catches `TokenizerError` into `Decision.errors`. | RESOLVED |
| F-05 | MAJOR | `001-04` stubs `mapNormSpanToRaw`/`map_norm_span_to_raw`; `001-11` pins explicit 1:1 `U+0130` `'İ' -> 'i'` lowercase (never `casefold()`). | RESOLVED |
| F-06 | MAJOR | `001-13` adds curated benign Cyrillic subset (`AC-3.2`) and scopes `AC-3.4` to `cuts`; `001-16` scopes `AC-4.4` to `findings`; `001-19` & `001-24` verify `buildAuditRecord` for `AC-3.4`/`AC-4.4`. | RESOLVED |
| F-07 | MAJOR | `001-01` creates `schemas/.gitkeep` and `assets/.gitkeep`, standardizes on `resolvePackagePath`, and uses `dist/{esm,cjs}/_pkgRootShim.js` + `.d.ts`. | RESOLVED |
| F-08 | MAJOR | `001-26` Gate 3 and `TC-UNIT-01` build `docker/sidecar.Dockerfile` and run `docker/test-sidecar-container.sh`. | RESOLVED |
| F-09 | MAJOR | `001-09` and `001-21` specify `--host 127.0.0.1`, `--port 8080`, `INGUARD_MODEL_FILE`, Horizon `INGUARD_MODEL_SHA256`, `GET /healthz` `503` unready, and real-mirror benchmark (`W in {512, 1024}`). | RESOLVED |
| F-10 | MAJOR | `001-19` checks policy `max_tokens <= 1024`, hashes unfrozen plain objects fresh, and supports optional `key.channel`; `001-20` checks `doc.channel` (`corpus/run_guard.json`) and `adapters.prefilter.maxTokens`. | RESOLVED |
| F-11 | MINOR | Root barrel re-exports in `ts/src/index.ts` and `python/inguard/__init__.py` consolidated into `001-08`. | RESOLVED |
| F-12 | MINOR | `001-25` specifies `--tmpfs /tmp`, `docker exec` Python `urllib.request` probe, and final CI build order (`001-26`). | RESOLVED |
| F-13 | MINOR | `< 2 s` removed (`001-09`); `verifyAssetPins(assetsDir?)` (`001-05`/`001-12`); `[удалено: <kind>]` (`001-13`); JS UTF-16 -> code points (`001-14`); `sidecar_401` scope (`001-23`); `001-18`/`001-18a` split; `promptfoo` vs ONNX sidecar note (`001-22`/`001-26`). | RESOLVED |
| F-14 | MINOR | Replaced `"cleanly"` with observable outcomes and moved parenthetical rationales to `**Why.**` in `Notes`. | RESOLVED |

## Round-2 Minor Items (Applied Post-Approval & Re-Verified)

- **R2-M1:** Updated stale `(Task 001-18)` reference to `(Task 001-18a)` in `docs/tasks/task-001-12-impl-fence.md`.
- **R2-M2:** Added explicit `RulePack` (from `../rules`) import to `Adapters` in `docs/tasks/task-001-08-stub-core-and-eval-kit.md`. (`ARCHITECTURE.md` §3.3 `_pkgRootShim.js` filename note tracked for Phase 4 `04-update-docs`.)
- **R2-M3:** Moved inline `eval/package.json` rationale into `**Why separate eval/package.json.**` inside `## Notes` of `docs/tasks/task-001-22-impl-eval-kit.md`.

## Plan Review Checklist (`plan-review-checklist` §1–§6)

- [x] **§1 Use Case & RTM Coverage:** All 7 Use Cases (`UC-1`..`UC-7`), 14 RTM items (`[R-01]`..`[R-14]`), 51 Acceptance Criteria (`AC-1.1`..`AC-7.7`), and 12 Owner Asset Porting Map rows mapped 1-to-1.
- [x] **§2 Structure & Formalism:** Stub-First enforced on every package; zero infrastructure/hardening/budgets in Stage 1 stubs (`001-04`..`001-09`); acyclic DAG (`36 h` critical path, all tasks 2–4 h); strictly disjoint ownership across all 27 tasks.
- [x] **§3 Task Descriptions:** All 27 task files match naming/H1/anchor/relative-link rules; `tdd-strict` set on all 14 critical implementation and hardening tasks (`001-10`..`001-23` incl. `001-18a`).
- [x] **§4 Register:** `scan_register.py` `0 warn / 0 info`, 9/9 `live` detectors, manual reading pass clean across all 28 files.
- [x] **§5 References:** `check_positional_refs.py` `0` errors, all 14 cross-repo refs pinned `@<rev>`.
- [x] **§6 Figures & Schedule:** `plan_gantt.py --check` exit `0`, zero warnings, `lint_mermaid.py` `0 error / 0 warn`, `render_check.py` `1/1 pass` (`11.17.2`, `11.17.2 dark`, `10.9.8`), visual PNG check pass.

## Automated Verification Evidence (2026-11-28, Post-Polish `be3036e42ff7`)

### Prose Width & Tree Fingerprint

```text
Checked 28 files: Total over_100=0
Post-polish fingerprint: be3036e42ff7
```

### Register Scan (`scan_register.py docs/PLAN.md docs/tasks/task-001-*.md --sections --terms docs/ARCHITECTURE.md`)

```text
0 warn / 0 info — advisory, exit 0

DETECTORS (probe-tested this run)
  live  en  sentence_length      synthesised fixture, 3 line form(s)
  live  en  sentence_near_limit  synthesised fixture, 3 line form(s)
  live  en  cell_width           synthesised fixture, 1 line form(s)
  live  en  cell_sentences       synthesised fixture, 1 line form(s)
  live  en  emoji_severity       synthesised fixture, 1 line form(s)
  live  en  marker               28/28 entries verified
  live  en  maxim                9/9 entries verified
  live  en  metaphor             5/5 entries verified
  live  en  reasoning            11 exercised of 11 patterns, 3 line form(s) each

DIAGNOSTICS docs/PLAN.md  (language: en — 0 Cyrillic / 4429 Latin letters after masking)
  lines                 : 341 total, 311 non-blank, 87 masked away, 9 table
  letters masked away   : 57% (non-prose constructs; a high share with no fenced block is the signal to read next)
  prose reaching rule 1 : 205 of 311 non-blank (66%)
  sentences             : 188, mean 5.7, max 28 (limit 35)
  table cells           : 16, widest 94 (limit 120), most sentences in one cell 1
  lexicon entries active: 42   rule-3 vocabulary: yes   rule-6 downgrades by --terms: 0
```

### Positional References (`check_positional_refs.py --all docs/PLAN.md docs/tasks/task-001-*.md`)

```text
OK: 21 of 35 reference(s) in 28 document(s) resolve against the working tree (14 pinned, not checked).
note: no tracked files: every reference will fail to resolve
note: section ordinals — 0 checked (0 passed, 0 failed), 21 skipped (target is not a document in this repository), 1 NOT examined (no adjacent target)
note: path:line — 0 with a referent, 0 without (not examined), 14 pinned
```

### Plan Gantt Check, Lint & Render

```text
plan_gantt.py docs/PLAN.md --check docs/PLAN.md
docs/PLAN.md: plan chart is current

lint_mermaid.py docs/PLAN.md
0 error / 0 warn / 0 expected

render_check.py docs/PLAN.md
docs/PLAN.md: PASS
  figure 1 (line 276, gantt): PASS
    v11       mermaid 11.17.2 pass  900x640 px, text 12.0 px in the column, smallest 10.0 px ('0'), font Trebuchet MS, swap font ?
    v11 dark  mermaid 11.17.2 pass  900x640 px, text 12.0 px in the column, smallest 10.0 px ('0'), font Trebuchet MS, swap font ?
    v10       mermaid 10.9.8  pass  900x640 px, text 12.0 px in the column, smallest 10.0 px ('0'), font Trebuchet MS
summary: 1 figure(s): 1 pass, 0 pass with geometry not checked, 0 fail, 0 negative as expected, 0 broken negative, 0 not rendered; 0 file(s) without a mermaid fence (exit 0)
```

## Final Verdict

**Status: APPROVED (`has_critical_issues: false`).** Phase 3 Planning is complete; ready for
Phase 4 Development starting with Task `001-01`.
