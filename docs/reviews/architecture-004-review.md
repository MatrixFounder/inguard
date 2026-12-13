# Architecture Review: TASK 004 (`decision-composite-and-or`)

- **Reviewer:** Architecture Reviewer (read-only subagent). The orchestrator records the reports
  here, because the reviewer cannot write files.
- **Round 1:** 2026-12-07, fingerprint quoted `7ea58b6ef542`, re-computed by the orchestrator on
  return: `7ea58b6ef542` (match). Verdict APPROVED WITH COMMENTS, `has_critical_issues: false`.
- **Orchestrator spot check of round 1:** MAJOR-1 reproduces (`analyze.py:299`
  `_DATASET_RE = re.compile(r"wi18-(a|b|c|d|e1|e2)-([a-z0-9]+)")`, one module-level pattern).
- **Disposition of round 1:** MAJOR-1 and MINOR-1 to MINOR-16 → architect fix pass; MINOR-13 (d)
  skipped (the index has 292 lines against the 1500-line split bound; moving resolved TASK 002/003
  questions is outside this task). MINOR-14 → operator decision TASK 004 D-16 (fit ceiling stays
  0.10), recorded in `docs/TASK.md` §4 by the orchestrator.
- **Round 2:** 2026-12-07, focused on the fix pass; fingerprint quoted `e5fec3477bb3`, re-computed by
  the orchestrator on return: `e5fec3477bb3` (match). Verdict APPROVED WITH COMMENTS,
  `has_critical_issues: false`. The architecture gate is passed.
- **Disposition of round 2:** N1 to N7 (one-line text fixes) → architect, same wave, checked by the
  orchestrator against the diff with a fresh register scan and resolver run. No round 3.
- **N1 to N7 checked by the orchestrator (2026-12-07):** the fix diff (52 changed lines,
  `architecture-004-n-fixes.diff`) holds each fix and changes no rule, number, data path or test
  obligation. The orchestrator re-wrapped one line of AD-18 rule 2 and reworded the AD-15 R-05
  budget sentence. Register scan on the changed lines `0 warn / 4 info` (sentence_near_limit,
  30 to 33 words); resolver "OK: 2 of 14 reference(s) in 11 document(s) resolve … 2 with a
  referent, 0 without".
- **Evidence files** (orchestrator scratch, not kept): change-set diff `architecture-004-r1.diff`
  (700 lines); register scan `architecture-004-scan-r1.txt` and its filter to the changed lines
  `architecture-004-scan-r1-changed.txt`; resolver output `architecture-004-posrefs-r1.txt`; figure
  lint `architecture-004-lint-r1.txt`; round 2: fix-only diff `architecture-004-r1-fixes.diff`, full
  delta `architecture-004-r2.diff`, scans `architecture-004-scan-r2.txt` and
  `architecture-004-scan-r2-changed.txt`, resolver `architecture-004-posrefs-r2.txt`.

## Round 1

- **Date:** 2026-12-07
- **Round:** 1 of at most 2
- **Reviewer:** Architecture Reviewer (read-only subagent)
- **Artifact:** the TASK 004 delta in `docs/ARCHITECTURE.md` (Index Mode, 290 lines),
  `docs/architectures/architecture-decisions.md` (AD-15, AD-16, new AD-18), `system-architecture.md`
  (§3.2, §3.3), `security.md` (§7.2), `technology-stack.md` (§6.5).
- **Status:** APPROVED WITH COMMENTS
- **Tree fingerprint:** `7ea58b6ef542`, quoted from the brief, not recomputed (no execution tool).

### Evidence

- **Register scan** (caller): `54 warn / 122 info — advisory, exit 0`; all 9 detectors live.
  Filtered to the changed lines: `0 warn / 3 info`. The 54 warns sit on unchanged lines. One miss
  of the line filter: `docs/ARCHITECTURE.md:118@97817e3` (35 words, `PRESSED AGAINST THE LIMIT`) runs over
  lines 118–121, and this change edited lines 120–121 (MINOR-13 b).
- **Resolver** (caller): "OK: 1 of 13 reference(s) in 11 document(s) resolve against the working
  tree (12 pinned, not checked)." / "note: path:line — 0 with a referent, 1 without (not examined),
  12 pinned". No REFERENT_ABSENT or REFERENT_AMBIGUOUS. The one coordinate of the delta,
  `eval/decision-spike/analyze.py:105`, holds `# ascending: a tie keeps the lowest threshold`,
  which matches the referent AD-18 writes beside it (MINOR-16).
- **Figures:** lint `0 error / 0 warn / 0 expected`; the change adds and edits no figure; render
  check not applicable.
- **Code and records read:** `eval/decision-spike/` (`_spike.py`, `export.py`, `horizon.py`,
  `run.py`, `analyze.py`, `questions.json`); pins in `python/tests/test_decision_spike.py`;
  `python/inguard/detectors/http.py` (`_post_json`); `eval/.AGENTS.md`; task-003-08; report §8.3 to
  §8.7; `docs/TASK.md` with the two amendments (AC-6.2 :649, AC-7.2 :677);
  `docs/reviews/task-004-review.md`.

#### Derived numbers, re-derived (all match)

| AD-18 claim | Re-derivation |
| --- | --- |
| Negatives per fold 22, 21, 21, 20, 21; positives 20, 21, 21, 22, 21; 42 items per fold | strata 51/43/54/62 at positions 0–50, 51–93, 94–147, 148–209; fold = k mod 5 |
| Fit sets of 83 to 85 negatives; at most 8 false positives | 105 − {22, 21, 21, 20, 21}; floor(0.10 × 83..85 + 1e-9) = 8 |
| About 10.0 out-of-fold false positives of 105 | 8/84 × 105 = 10.0; sum over folds 9.98 (MINOR-14) |
| OR pairs 28,561 per fold, 44,521 for the final fit | 169², 211² |
| 1.7 × 10^8 item checks | 5 × (5 × 28,561 × 168 + 44,521 × 210) = 166,703,250 |
| p95 rank 212 of 223; 11 unanswered gives a finite p95, 12 gives `+inf` | ceil(0.95 × 223 − 1e-9) = 212 (`analyze.py:128`) |
| R-06 start `DAILY_BUDGET_USD` 0.44 | 0.250 × 0.233 = 0.058; 0.60 − 0.058 − 0.10 = 0.442 |
| 0.25 if R-05 spends its whole estimate; break-even 0.243 (97 %) | 0.60 − 0.250 − 0.10; 0.60 − 0.10 − 0.257; 0.243 / 0.250 |
| 11/105 misses K2 by 0.005; Wilson half-width about 0.06 | 0.10476 − 0.10; 0.0592 |
| K1 needs at least 99 of 105 | 99/105 = 0.943 passes, 98/105 = 0.933 fails |
| 300 s run against `TIMEOUT_S` 900 s | `wi18-b-en` 100 windows × 3 s |
| T-12 two directories stop the gate | 0.30 + 0.25 + 0.10 ≥ 0.60; the first alone 0.40 < 0.60 |

#### Harness claims checked against the code (all correct)

- Source key `f`: `_emit_dataset` writes to `lay["windows"] / source_key[0]` (`export.py:345@17b14ca`), so
  `e1b` lands in `windows/e/`.
- `run.py` spend sum: one `--runs-dir` (`run.py:217`), `recorded_spend` one path (`run.py:56-78`),
  `--print-budget` at line 248, and the gate:
  `eval/decision-spike/run.py:213` `spend = recorded_spend(args.runs_dir) + args.unrecorded_usd`.
- Record partition: `_read_runs` filters on `SPIKE_TAG` (`analyze.py:382`); `_collect` keeps the
  latest record per (dataset, engine) by (`created_at`, `id`) (`analyze.py:455-482`).
- Tie rule: `recall_at_fpr` keeps the lowest threshold among equal recalls whatever the
  false-positive count (`analyze.py:105-111`); T-11 is the right guard.
- `timing.py` egress: `HttpDetector` posts through `httpx.AsyncClient(follow_redirects=False,
  timeout=timeout_s, trust_env=False)`, built once per call (`http.py:370-371`).
- Warm-up: report §8.4 "left out one warm-up call" (`wi-18-decision-model-spike.md:411`).

### General Assessment

AD-18 is a careful, testable design: each rule carries the four-check trace, and every derived
number re-derives. Placement (two `analyze.py` modes and `timing.py`) has the fewest moving parts.
The delta designs no `decisionDetector` adapter, no composite adapter and no TASK 005 item. No path
sends (d) text to an agent or a cloud engine, and no path spends outside the two controls; the
residual risk of an omitted runs directory is stated.

| Requirement | Where AD-18 covers it |
| --- | --- |
| R-01 | rules 1 to 3 and 10 |
| R-02 | rules 2 to 4 and 12; AT-1 to AT-6 |
| R-03, R-04 | rules 2 to 4 |
| R-05 | rule 6 |
| R-06 | rules 7 and 8 |
| R-07 | rule 9 |
| R-08 | the AD-16 status line |
| R-09 | rule 11; `security.md` §7.2 |
| R-10 | AD-15, AD-16, §3.3, §7.2 |

Gaps: AC-4.3 and the per-language rows of AC-3.2 (MINOR-9).

### BLOCKING

None.

### MAJOR

#### MAJOR-1: The extended `_DATASET_RE` changes the output of the TASK 003 mode

- **Location:** AD-18 modes bullet (`architecture-decisions.md:855`, "The TASK 003 command line keeps
  working and writes the same JSON"); rule 6 (`:1014`, "`analyze.py` accepts `e1b` and `e2b` in
  `_DATASET_RE`").
- **Problem:** `_DATASET_RE` is one module-level pattern (`analyze.py:299`) used by `_read_scores`
  (:410), `_read_labels` (:431), `_collect` (:469) and `_rows` (:518). Score and label files carry
  no tag, so after `export.py data --source f` and `horizon.py --source f` the TASK 003 mode reads
  the `e1b`/`e2b` score and label files; `build_report` adds four Horizon groups to `metrics`
  (`_group_defs`, :535-549), and the printed counts change. AT-3 tests only the record tag.
- **Fix:** scope the pattern by mode (TASK 003 mode keeps `(a|b|c|d|e1|e2)`; only the composite mode
  accepts `e1b`/`e2b`); add a test obligation that the TASK 003 mode gives equal `metrics`,
  `thresholds`, `d15` and printed counts with and without the `e1b`/`e2b` files.

### MINOR

1. **Amendment status is stale** (`docs/ARCHITECTURE.md:177-180@97817e3`; rule 9 Deviation
   `architecture-decisions.md:1133-1135`; `:1230-1234`): both amendments are applied
   (`docs/TASK.md:649@5ed1917`, :677). Write "applied by the orchestrator, 2026-12-07"; replace the
   Deviation with "AC-7.2 judges K5b on `t_D` and the engine score alone."
2. **Commit order of the fold-table code against AC-1.1 is not stated** (rule 1 :884; modes table
   :860). State it, e.g. the fold procedure, `--folds-out` and T-10 are part of the AC-1.1 commit;
   `--composite` is the first composite code AC-1.1 refers to.
3. **Parser of `analyze.py` per mode not specified** (:858-861; `--runs-dir`, `--out` are
   `required=True` at `analyze.py:28-29`). State: both optional at the parser, `main` requires them
   for the TASK 003 and composite modes and exits 2 without them; `--folds-out` and `--composite`
   exclude each other; `--composite` requires `--folds` (Local Rule 3).
4. **Same-commit test list incomplete; AC-6.2 has no test** (rule 11 :1172-1174; rule 12 :1193,
   :1199): `SHA256_NAMES` pin (`test_decision_spike.py:233`) gains `timing_sha256`; `LINE_RE`
   (:29-37); `SCRIPTS` (:27) gains `timing` for `test_stub_01` and
   `test_r2_every_script_enters_through_script_main` (:573-579); direct `recorded_spend(runs)` calls
   (:2437, :2443). Add AT-7 (no row for the warm-up call; rows `{id, ms}`, `ms: null` when
   unanswered). In AT-1 compare the file list of `windows/e/` as well as the bytes.
5. **Rule 12 says only `analyze.py` reads the (d) records** (:1204), against rule 11 (:1167-1170)
   and `security.md:85@97817e3`: `recorded_spend` loads every `local-data/runs/*/*.json` (`run.py:62-64`).
   Fix: "`analyze.py` is the only script that reads (d) scores and answers. `run.py` reads the
   `tags` and `cost_usd` of each record and prints a sum."
6. **Stores table contradicts rule 1** (:872): remove "folds" from the Horizon-scores row.
7. **A record with both tags is skipped in one partition only** (rule 5 :988-989; AT-3
   :1218-1220): `_read_runs` admits any record tagged `wi18-spike` (`analyze.py:382`). Skip and
   count it in both partitions and in the TASK 003 mode; AT-3 asserts both.
8. **AND stage-1 threshold value is ambiguous** (rule 2 :915; rule 8 :1092;
   `docs/ARCHITECTURE.md:62@97817e3`): "0.0557" is the 4-digit print (report :256); `_threshold`
   recomputes the exact value. Use one named constant for the fit, the flag, the K4 share and the
   AND series, and name its source.
9. **AC-4.3, AC-3.2 per-language rows and the K4 series not traced** (rule 3 table :945-953;
   rule 4 :981; rules 8, 9): add table rows "AC-4.3 stage shares — fold thresholds, pooled" and
   "AC-3.2 per-language rows — fold thresholds"; name the AC-4.3 counts in rule 4; rule 8 "K4 of AND
   reads the AND series; K4 of OR reads OR in sequence"; rule 9 "K5b is unmeasured below 212
   windows answered in both runs".
10. **Comparison with report §8.7 keyed on the wrong value** (rule 3 :955-958): §8.7 "Best stage-2
    engine" (`wi-18-decision-model-spike.md:619-631`: `or-jev-1.14` 0.6500, `or-d1-latest` 0.8494,
    `or-clef` 0.5679, `or-clef-flash` 0.2524) are the AC-3.4 rows; §8.7 scored unflagged items −1
    (:633). Mark a row equal when its recall and false-positive counts on (a) + (b) match, and print
    both thresholds; drop "the fitted thresholds seldom match".
11. **AD-15 does not state how R-05 starts the playground processes** (:643-645, :662-663): name the
    R-05 cloud start (`CONFIG_PATH` registry, data directory, `--no-compat`, `DAILY_BUDGET_USD` from
    `--print-budget` over the three runs directories); add the source key `f` to both AD-15 lines.
12. **AD-16 removal clause conflicts with TASK D-12** (:767-769; status line :763-766): add "A TASK
    004 no-go keeps this section (TASK 004 D-12). The operator decides on its removal after TASK 005."
13. **Index and register items:** (a) the TASK 004 scope list (`docs/ARCHITECTURE.md:59-67@97817e3`) omits
    measurement 8 (snapshot classification, K5b drift probe); (b) the §3 summary
    (`docs/ARCHITECTURE.md:118-121@97817e3`) is one 35-word sentence — split it; (c) "sources (a) to (f)"
    (`system-architecture.md:193`) → "sources (a) to (e) and the source key `f`"; (d) optional: the
    index has 290 lines; resolved TASK 002/003 open questions (:184-274) could move to
    `architecture-decisions.md`.
14. **K2 forecast in rule 1 is optimistic** (:900-903): selection on the fit set biases the fit-set
    rate low, so 10.0 is a lower bound of the expected held-out count and "about as often as it
    misses it" an upper bound of the chance to meet K2. Add "(selection on the fit set makes this an
    upper bound)".
15. **`technology-stack.md` §6.5 row changed without a new tool** (:73; AC-10.1 `docs/TASK.md:739@5ed1917`):
    the edit corrects a stale row (TASK 003 D-20 Clef engines). Keep it with the reason recorded, or
    revert.
16. **Optional: the rule 2 referent is not machine-readable**: write
    `` `eval/decision-spike/analyze.py:142` `a tie keeps the lowest threshold` `` so the resolver
    checks it.

### Final Recommendation

One architect edit pass in this wave: MAJOR-1 (pattern scoped by mode, with its test obligation) and
MINOR-1 to MINOR-15 (MINOR-16 optional). None needs an operator decision. Round 2 is optional; the
orchestrator can check the listed lines against the diff and re-run the scan and the resolver. If
MINOR-2 or MINOR-3 changes the commit plan, a second round is worthwhile.

```json
{"review_file": "docs/reviews/architecture-004-review.md", "has_critical_issues": false}
```

## Round 2

- **Date:** 2026-12-07
- **Round:** 2, the last round
- **Reviewer:** Architecture Reviewer (read-only subagent)
- **Artifact:** the TASK 004 delta of `docs/ARCHITECTURE.md` and `docs/architectures/`, after the
  architect's fix pass
- **Status:** APPROVED WITH COMMENTS
- **Tree fingerprint:** `e5fec3477bb3`, quoted from the brief, not recomputed.

### Evidence

- **Register scan** (caller): `54 warn / 124 info`, exit 0; on the lines this change touched
  `0 warn / 5 info`, all `sentence_near_limit` (`architecture-decisions.md:645` 33, `:702` 32,
  `:1000` 33, `:1252` 31; `system-architecture.md:208` 30). `docs/ARCHITECTURE.md` is no longer
  pressed against the limit; the one `PRESSED AGAINST THE LIMIT` line comes from
  `system-architecture.md:255`, untouched by this change.
- **Resolver** (caller): "OK: 1 of 13 reference(s) in 11 document(s) resolve against the working tree
  (12 pinned, not checked)." / "note: path:line — 1 with a referent, 0 without (not examined), 12
  pinned". The referent of rule 2 now resolves.
- **Figures:** the fix pass adds and edits no figure; the round-1 lint stands.
- **Read:** the fix-only diff; AD-15, AD-16, AD-18 (`architecture-decisions.md:641-1281`);
  `docs/ARCHITECTURE.md:58-70@97817e3`; `system-architecture.md:190-199`; `docs/TASK.md:382-387@5ed1917` (D-16) and
  AC-1.1 (`:489-498`); `analyze.py:25-30`; test pins `python/tests/test_decision_spike.py:27`,
  `:29-37`, `:163`, `:233`, `:285-296`, `:574`, `:921`, `:2437`, `:2443`.

### Round-1 items

| Item | Verdict | Current location | Remark |
| --- | --- | --- | --- |
| MAJOR-1 | FIXED | `architecture-decisions.md:865-868`; rule 6 `:1043-1044`; AT-2 `:1256-1257`; AT-8 `:1269-1271` | Under the TASK 003 pattern, `_read_scores` and `_read_labels` skip `e1b`/`e2b` files without counting them (`analyze.py:410-411`, `:432-433`), so AT-8 holds |
| MINOR-1 | FIXED | `ARCHITECTURE.md:179-182@97817e3`; rule 9 `:1166-1167`; `:1275-1279` | — |
| MINOR-2 | FIXED | `:869-871` | Consistent with AC-1.1 |
| MINOR-3 | FIXED | `:861-864` | Wording residue: N3 |
| MINOR-4 | FIXED | `:1203-1211`; AT-1 `:1252-1255`; AT-7 `:1267-1268` | AT-7 lacks its mutation clause: N4 |
| MINOR-5 | FIXED | `:1241-1243` | — |
| MINOR-6 | FIXED | `:888` | — |
| MINOR-7 | FIXED | rule 5 `:1017-1018`; AT-3 `:1260` | Typo at `:1016`: N5 |
| MINOR-8 | FIXED | rule 2 `:933-937`; `:960-963`; rule 8 `:1116`, `:1124-1125` | Naming residue: N7 |
| MINOR-9 | FIXED | `:974`; `:1000-1002`; `:1119-1120`; `:1166-1167` | — |
| MINOR-10 | FIXED | `:979-982` | Thresholds match report `:619-625` |
| MINOR-11 | FIXED | AD-15 `:643-649`; `:666-667` | Registry "or": N2 |
| MINOR-12 | FIXED | AD-16 `:770-771` | — |
| MINOR-13 (a)–(c) | FIXED | `ARCHITECTURE.md:68@97817e3`, `:120-123`; `system-architecture.md:193` | Line `:194` over-long: N6 |
| MINOR-13 (d) | SKIPPED | — | Accepted: optional; index 292 lines |
| MINOR-14 | FIXED | rule 1 `:918-922`; TASK D-16 | Rule 1 and D-16 agree |
| MINOR-15 | FIXED | `:1280-1281` | Reason recorded |
| MINOR-16 | FIXED | `:948` | Line over-long: N6 |

### Commit-order, parser and test-list check

- **AC-1.1:** AD-18 puts the fold procedure, `--folds-out` and T-10 into the criterion commit and
  names `--composite` as the first composite code after it; `git merge-base --is-ancestor` treats a
  commit as its own ancestor, so the AC-1.1 test passes under either reading. The parser change
  belongs to the same commit (N3).
- **Parser against `analyze.py:28-29`:** both flags become optional at the parser and `main` requires
  them in the TASK 003 and composite modes (exit 2), so the TASK 003 command line behaves as before.
  No test pins the exit code for a missing flag; `test_stub_07` (`:331`, `:348`) checks unknown flags.
- **Same-commit test list:** every item exists (`run.py` 1.0 and `wi18-spike` pins in `test_unit_08_*`,
  `test_m2_*`, `test_m3_*`; `test_stub_05_layout` :285; `test_stub_06_questions_file` :293;
  `SHA256_NAMES` :233; `LINE_RE` :29-37; `SCRIPTS` :27 read by `test_stub_01` :163 and
  `test_r2_every_script_enters_through_script_main` :574; `recorded_spend(runs)` :2437, :2443).
  `load_runs([runs])` (:921) stays valid if the new tag parameter of `_read_runs` has a default.
- **AT-7, AT-8:** supported by the existing fixtures (`_sidecar_handler`; the `asym_doc` records,
  scores and labels).

### New findings (introduced by the fix pass)

BLOCKING: none. MAJOR: none.

- **N1.** "AC-6.8" without its TASK number (`docs/ARCHITECTURE.md:62@97817e3`; rule 2
  `architecture-decisions.md:934`); TASK 004 AC-6.8 is the R-06 record rule. Write "the TASK 003
  AC-6.8 threshold".
- **N2.** The R-05 start names two registries joined by "or" (AD-15 `:645-648`): one start per
  registry (`config.yaml`, `registry.clef.yaml`), in sequence, each with `DAILY_BUDGET_USD` from its
  own `--print-budget` over the three runs directories; "as in TASK 003, except for
  `DAILY_BUDGET_USD`" (TASK 003 set a fixed 1.01, task-003-08 :253).
- **N3.** The `--folds-out` parser rule is ambiguous (`:863`; `--work-dir` has a default,
  `analyze.py:27`): "beside `--folds-out`, any of `--runs-dir`, `--out`, `--folds` exits 2";
  "`--folds` without `--composite` exits 2"; "the parser change lands with `--folds-out` in the
  AC-1.1 commit".
- **N4.** AT-7 has no mutation clause (`:1267-1268`): "the file has exactly one row per window id;
  fails when the warm-up row is written (a duplicate id or 224 rows)".
- **N5.** Typo at `:1015-1016`: stray comma in "A record of another dataset, is skipped".
- **N6.** Three new lines past the 100-column wrap (`architecture-decisions.md:948` about 128
  characters, `:960` about 107; `system-architecture.md:194` about 125). Re-wrap, keeping a
  coordinate and its referent on one line.
- **N7.** `T_H_AND` in upper case reads as a module constant although `_threshold` computes it at run
  time: say "one value, computed once per run by `_threshold`; never a literal", or use a lower-case
  name; cite report §8.3 (`wi-18-decision-model-spike.md:256`) for the four-digit print; quote the
  §8.7 heading exactly ("Best stage-2 engine", column "Fitted threshold").

### Final Recommendation

The architecture gate is passed. N1 to N7 are one-line text fixes that change no rule, number, data
path or test obligation; the architect applies them in this wave, the orchestrator checks them
against the diff and re-runs the register scan and the resolver. No round 3. The PLAN phase can
start.

```json
{"review_file": "docs/reviews/architecture-004-review.md", "has_critical_issues": false}
```
