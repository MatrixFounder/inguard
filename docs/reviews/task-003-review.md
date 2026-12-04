# Task Review: TASK 003 (`redos-residuals-decision-spike`)

- **Reviewer:** Task Reviewer (read-only subagent). The orchestrator records the reports here,
  because the reviewer cannot write files.
- **Round 1:** 2026-12-03, fingerprint quoted `71ab7c5a52ad`, re-computed by the orchestrator on
  return: `71ab7c5a52ad` (match). Verdict CHANGES_REQUESTED, `has_critical_issues: true`.
- **Round 2:** 2026-12-03, fingerprint quoted `1e6c18ea7bde`, re-computed on return: `1e6c18ea7bde`
  (match). Verdict APPROVED, `has_critical_issues: false`.
- **Disposition of round 1:** B-1 → operator decision D-7 (record only). M-1 → operator decision
  D-8 (equivalent rewrite allowed). M-2 to M-6 and MINOR 1 to 14 → TASK edits, checked in round 2.
- **Disposition of round 2:** N-1 to N-9 and the open parts of MINOR 4 and MINOR 11 → one TASK edit
  pass before ARCHITECTURE, checked by the orchestrator against the diff. MINOR 11 → D-12, marked
  as an analyst reading pending operator confirmation (T3-OQ-3).
- **Later amendments (Architecture phase):** AC-8.1, AC-8.3 and AC-8.4 match AD-16. D-13, the §2.1
  shapes table, AC-4.1 (81 delimiter cases), AC-4.3 (37 vectors, total 145), AC-4.5, AC-4.10 and
  OQ-4 follow AD-14. They are reviewed with the architecture (`architecture-003-review.md`).
- **Evidence files** (orchestrator scratch, not kept): register scans `task-003-scan.txt`,
  `task-003-scan-r2.txt`; measurements `task-003-r2-measurements.txt`.

## Round 1

- **Date:** 2026-12-03
- **Reviewer:** Task Reviewer (read-only subagent)
- **Artifact:** docs/TASK.md
- **Tree fingerprint (from the brief):** `71ab7c5a52ad`. I can't compute fingerprints, so this reading is pinned to that value. If the tree changed after it was taken, this review does not cover the change.
- **Verdict: CHANGES REQUESTED** (role status BLOCKING): 1 blocking, 6 major, 14 minor.

### Evidence used
- **Register scan** (supplied by you, exit 0): 0 warn, 1 info. The info item is `head` at line 475, used literally ("pull request head"), so it stays. All 9 detectors are live. Diagnostics show max sentence length 29 against a limit of 35, so nothing is pressed against the limit.
- **Positional-ref resolver** (`check_positional_refs.py`): NOT RUN, no output was supplied. I checked the one `path:line` coordinate by hand: `.github/workflows/ci.yml:619` is the `-r ci/locks/checkov.lock` install line.
- **Figure lint:** not applicable, the TASK has no figure.
- **Full regression:** NOT RUN, as you said. A TASK review doesn't need it.
- **`skill-session-state` script:** skipped, because I'm read-only.
- **Things I verified by reading:**
  - All 16 §2.1 patterns match the SEC-19 record verbatim.
  - `corpus/rules.json` section sizes: 13, 18, 16, 25, 27.
  - `smoke_dataset.jsonl` has 20 EN items.
  - D-6 class sums: 38, 29, 13. The `low` items are hard negatives (benign text with trigger words), so the mapping is sound.
  - `kind: classifier` and `WindowMeta{windowIdx, score}` exist.
  - None of the 16 §2.1 patterns and none of the 5 new accept patterns is already in `corpus/redos.json`. The two AC-2.3 patterns are already there, at lines 5 and 10.

### General assessment
Coverage is complete:
- SEC-18 recheck → R-05.
- SEC-19 gap 4 and residual 9 → R-01; gap 6 → R-02; residuals 7 and 8 → R-03.
- WI-18 → R-06, R-07, R-08.

The operator's three answers appear in D-2, D-3 and D-4, and R-08 is MVP `No` behind the R-07 gate. The SEC-18 reasoning holds (see focus question 4).

The defects:
- One acceptance criterion contradicts an operator decision.
- Some reject criteria have no pass bar.
- Some accept vectors cannot tell a correct rule from a naive one.
- Two spike criteria contradict each other, and the spike's measurement units are partly undefined.

### BLOCKING

**B-1 — AC-5.6 contradicts AC-5.2 and D-3, and UC-3 A1 describes the generator wrongly (lines 382, 388–389, 170–171, 263–265).**
- AC-5.6 says the task regenerates the lock "when the first trigger of AC-5.3 has fired". AC-5.2 requires `ci/locks/checkov.lock` to be byte-identical to `0efbcf9`. The operator's answer (D-3) was "keep the lock". If the trigger fires before the release step, no developer can pass both criteria.
- The trigger can realistically fire in that window: the spike and the operator gate make the task likely to last more than 7 days.
- UC-3 A1 understates the mechanism. `docker/generate-locks.py` is all-or-nothing over eight locks (lines 41–42, 292), and checkov is pinned in `TOOL_REQUIREMENTS` (line 70).
- Per `ci/locks/.AGENTS.md`, the two `AGE_EXCEPTIONS` fail any regeneration after 2026-12-05 until they are removed.
- So "regenerate checkov.lock" in practice means editing the pin, removing the exceptions, and rewriting the core, dev, sidecar, build and pip-audit locks too. That is an unplanned change to the library's tested dependency closure at release time.
- **Fix — choose one and make D-3, AC-5.2, AC-5.6, UC-3 A1 and §7 agree:**
  - (a) AC-5.6 only records the fired trigger in the SEC-18 note, and the lock stays as D-3 says.
  - (b) The operator amends D-3. AC-5.2 becomes conditional. UC-3 A1 states the real procedure: bump `TOOL_REQUIREMENTS`, regenerate all eight locks, remove stale `AGE_EXCEPTIONS`, run the full CI.
- (b) fits the operator's "fix in this task" rule (line 134). But "keep the lock" is an operator decision, so this needs an OQ or an operator answer before ARCHITECTURE.

### MAJOR

**M-1 — The OQ-3 default does not cover the case it exists for (lines 331, 333–334, 513–517, 494).**
- The SEC-19 record says that carrying the chain through a variable-width element rejects `ru-core.yaml:override` even with a subset condition.
- OQ-3's default is "no rewrite; the Architect designs a rule that keeps both accepted". If no such sound rule exists, AC-1.1 (MVP Yes, unconditional) and AC-1.3 deadlock.
- §7's "else `mitigated`, residual listed" implies a gap may survive, but no acceptance criterion says which one wins.
- **Fix:** state the precedence. For example: AC-1.3 wins, the gap-4 sub-shape that `override` needs stays a listed SEC-19 residual, and AC-1.1 is narrowed at ARCHITECTURE review. Better, ask the operator now (`requirements-analysis` "DO NOT leave important decisions for later"). Also state what "equivalent" means for a rewrite: identical results on `corpus/rules.json` and `smoke_dataset.jsonl`.

**M-2 — The bar for a justified rejection is wrong, and one branch can't fail (lines 361–369, 375).**
- AC-4.4 accepts "a timing measurement that shows super-linear growth". Quadratic total time is super-linear, but C-2 deliberately accepts it: `.*x`, rule 4 `^.*password.*$`, and SEC-1's "linear per start" false rejections.
- The precedent bar is cubic. CHANGELOG 0.2.0 entry 13 says "take cubic time", and the Task 002-40 review counted newly rejected patterns that were "cubic".
- "Or the reason the rejection is kept" accepts any reason, so that branch can never fail.
- The list may run to thousands of patterns, which makes per-pattern timing unbounded work.
- AC-4.5 collects n and 2n times for the §2.1 patterns but sets no pass bar. Three of them have no recorded time (`(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!`, `(?:-a*){2,}a{1,3}(?:--*a){2,}!`, `.*(?=(?:password|secret).*x)`).
- **Fix:**
  - Define the bar, e.g. a time ratio of at least 6 for n→2n in at least one runtime, with kill timeout T. The record shows about 7–7.5 for cubic.
  - Time a seeded subset of at most N listed patterns.
  - Route every listed pattern that misses the bar into the AC-4.8 SEC-1 list.
  - Say what happens to a §2.1 pattern that misses the bar: drop it from AC-1.1, AC-2.1 or AC-3.1, or keep it and list it as a false rejection.

**M-3 — Accept (near-miss) vectors do not discriminate, and some are missing (lines 335–336, 341–343, 349, 222–223, 466–469).**
- `[ab]*[-]{1,3}[cd]+!` has two repeats that don't overlap, so every rule accepts it. It tests nothing.
- There is no near-miss for gap 9 or residual 8.
- UC-1 A2 tells users to rewrite with "a leading `^`", but rule 4 exempts a pair after `^` only when assertions alone follow it. `^(?:ab)+a(?:ba)+!` therefore likely stays rejected, and the CHANGELOG advice could be wrong for some shapes.
- SEC-1 documents the `(?=\s|$)` ending as a workaround; UC-1 A2 omits it.
- **Fix:**
  - Replace the weak vector.
  - Add near-misses that a naive rule would reject. Candidates, each to be measured at `0efbcf9` first: `.*(?=c{1,3}x)` for gap 9; `.*(.*)` for residual 8 (nothing required after the head); `(?:ab)+b(?:ba)+!` for gap 6; `.*(?:password|secret).*(?=\s|$)` and `^.*(?:password|secret).*$` for gap 4.
  - Make AC-9.2 require that every rewrite example in the CHANGELOG action is an accept vector in `corpus/redos.json`.

**M-4 — Group-wrap invariance tests only one direction (lines 350–352).**
- AC-3.4 checks `X(Y)` and `X(?:Y)` only. R-03's title says group bodies are transparent, and the mirror of residual 7 is a fixed-width element at the end of a group body hiding the repeat before it.
- Candidate: `(.*secret).*$` against `.*secret.*$`. I could not measure it.
- **Fix:**
  - Add `(X)Y`, `(?:X)Y` and `(X)(Y)` to AC-3.4.
  - Measure `(.*secret).*$` at `0efbcf9` before ARCHITECTURE. If it is accepted, it is an unlisted open shape and belongs in this task under the line-134 rule.
  - Say whether "the verdict" includes the reason code.

**M-5 — The transcript privacy criteria contradict each other and only detect a leak after it happens (lines 422–424, 429–431, 506–509).**
- AC-6.8 bans "any identifier derived from" transcript text. AC-6.11 requires the sha256 of the (d) dataset file, which is derived from it.
- AC-6.8 checks run records after the fact. A transcript sent to OpenRouter can't be recalled, and the operator's constraint was "never sent to OpenRouter".
- **Fix:**
  - AC-6.8: allow exactly one derived value, the whole-file sha256 of AC-6.11. Forbid per-item ids, file names and per-item hashes.
  - Add a preventive criterion: every (d) run executes in a playground process started without the OpenRouter key, and the hand-back quotes the `engines` array of each (d) run record. The playground stores `engines[{engine_id, kind, …}]` per run (`app/dataset_run.py` line 106), so this is checkable.
  - Add to OQ-1 the retention and deletion of the copies in the playground's `datasets/` and `runs/`.

**M-6 — Spike units and labels are undefined in three places (lines 396–399, 405–421).**
- **Source (c):** the dataset has no language field. To my knowledge, not verified here, it mixes English and German items. AC-6.5 ("each item asked in its own language", RU and EN questions only) and the per-language metrics of AC-6.6 can't be met without a rule. The split (train, test or both) is also unstated.
- **Source (d):** nothing says how transcripts are labelled (all negatives, giving false-positive rate only?). Transcripts will span several windows. AC-6.4 defines windows but not the metric unit: per window, or per item scored by the max over its windows (mirroring `runGuard`).
- **AC-6.7:** it proposes a threshold and reports recall on the same data, so the go/no-go numbers are in-sample.
- **Fix:**
  - State the language rule for (c) (filter to EN, or detect language and drop the rest) and the split.
  - State the labels for (d) and the scoring unit for multi-window items.
  - Pick the threshold on one part of the data and report it on another (e.g. deepset `test`), or state the bias in the report.
  - Add "question" to the metric key if more than one question per language is allowed.

### MINOR

1. **Lines 61 and 65:** `\|` is the Markdown table escape. An agent reading raw text may copy `(?:password\|secret)` as written. That makes a literal, fixed-width string, which `0efbcf9` already rejects, so the vector would pass without testing anything. Add a note under the table, and add a red-before-green criterion: every new reject vector returns `ok: true` at `0efbcf9` in both runtimes.
2. **Lines 67–68:** "per pattern" overstates. The record gives times for 13 of the 16 patterns.
3. **Lines 359–360:** AC-2.3's two patterns are already vectors (`corpus/redos.json` lines 5 and 10). State the expected count: 16 + 5 = 21 new vectors, 129 in total.
4. **Lines 362 and 372–374:** say whether the 30,000-pattern sweep and the speed bound are CI tests or hand-back evidence. CI timing bounds flake. Give the kill-timeout value for AC-4.5. AC-4.6 should say "in each runtime".
5. **Lines 96–97 and 383–385:**
   - The PyPI evidence covers checkov 3.4.7–3.4.14 only, so "each such release" should be scoped to those.
   - Trigger 1 should read "a checkov release newer than 3.4.14 that allows …"; otherwise an old, loosely pinned release could count as fired.
   - Give the reason for 2027-01-04, and say who watches for trigger 1.
6. **Lines 139, 290, 425:** the playground's `DAILY_BUDGET_USD` (default 1.0) is a per-day cap. It does not enforce a 1 USD total across days, so UC-4 A2 needs a stated mechanism, e.g. sum the budget records before each cloud run. Also, the operator was told "under 1 USD", while the TASK says "at most".
7. **Lines 126–128 and 274–275:** the Horizon model is not cached locally. Add its download and the D-7 digest check to the UC-4 preconditions, plus an alternative scenario for a digest mismatch.
8. **Lines 429–430 and 140–141:**
   - The playground report computes Brier, ECE and threshold agreement only (`app/reports.py`). ROC AUC, recall at a fixed false-positive rate and Wilson intervals need an inguard-side analysis script, and AC-6.11 should name it.
   - State that writing into the playground's git-ignored `datasets/`, `runs/` and `reports/` is not a "change to the playground".
9. **Line 412:** reword to "the highest recall at a false-positive rate of at most 1 % / 5 %". With 29 negatives, no threshold gives exactly 1 %.
10. **Line 395:** say whether `canary_accepted_residuals_en` (2 injections that L1 misses) and `scan_vectors` are in source (b) or out, and why.
11. **Lines 176–177:** D-4 paraphrases the operator. "Local d1 only, never sent to OpenRouter" became "local engines only", and "after a licence check" was dropped. Quote the operator, and state that the local Horizon baseline on (d) is covered.
12. **Lines 485 and 497:** "every record flips" contradicts SEC-1 and SEC-18, which stay. WI-18 has no outcome for "go, but R-08 cut later" (D-2 calls R-08 cuttable).
13. **Lines 450–454 (R-08):**
    - AC-8.4: name `detector_error`, per rule C-11, or state that no new closed code is added. A new code would change the schema.
    - AC-8.3: say which question is asked: the measured one, by sha256, and how the language is chosen.
14. **Lines 178–179:** CHANGELOG 0.2.0 has entries 12 and 13, not "R-13". Cite "TASK 002 R-13 (CHANGELOG 0.2.0 entries 12–13)".

### Answers to the six focus questions
1. **Coverage:** every named item maps to a requirement and to acceptance criteria. The operator's answers are reflected, with the D-4 paraphrase (MINOR 11) and the AC-5.6 conflict with "keep the lock" (B-1).
2. **Binary criteria:** these fail the test: AC-4.4 and AC-4.5 (M-2), AC-3.4 scope (M-4), AC-6.8 against AC-6.11 (M-5), AC-6.5, AC-6.6 and AC-6.7 units (M-6), AC-1.3 on the rewrite path (M-1), and AC-5.2 against AC-5.6 (B-1).
3. **C-2 and the record:**
   - All 16 patterns are verbatim.
   - No accept vector contradicts a C-2 rule. `[ab]*[-]{1,3}[cd]+!` is merely useless as a test (M-3).
   - The UC-1 A2 "leading `^`" advice may contradict rule 4 for shapes that end in a required character (M-3).
4. **SEC-18 reasoning holds.**
   - The generator compares `now` against the newest file's upload timestamp (`timedelta(days=7)`, line 268). So 3.4.14 becomes eligible at 2026-12-08 12:20 UTC, and nothing uploaded after 2026-12-01 is eligible on that date.
   - "On or before 2026-12-01" is therefore a correct upper bound, and every release in it requires `asteval==1.0.6`.
   - The requirement metadata of 3.4.13 and 3.4.14 can be read today; age limits installation, not reading. D-3's rejection of a 2026-12-08 recheck is sound.
5. **Spike feasibility:**
   - It can run:
     - all four engines exist, MLX weights are cached, and dataset runs take an explicit engine list;
     - the run record stores engines and per-answer snapshots;
     - the playground limit is 5,000 items;
     - estimated cost is about 0.05 USD (roughly 840 items × 3 cloud engines at WI-18's per-call prices).
   - Gaps: the Horizon download (MINOR 7), the analysis script (MINOR 8) and the daily-versus-total budget (MINOR 6).
   - The privacy constraint can be checked after the fact through run-record `engines`, but needs a preventive control and the sha256 wording fix (M-5).
6. **Open Questions:**
   - OQ-3 should become a decision now, or carry a complete fallback (M-1).
   - Missing questions:
     - what happens when the AC-5.3 trigger fires before release (B-1);
     - the language and split of (c) (M-6);
     - the labels of (d) (M-6).
   - OQ-2 can stay with the operator. I suggest the report fix its proposed go criterion before the runs, so the criterion is not tuned to the results.

### Final recommendation
Send the TASK back to the analyst for B-1 and M-1 to M-6, and fix the MINOR items in the same pass under the standing rule. B-1 needs the operator's choice between option (a) and option (b). Before ARCHITECTURE starts, measure at `0efbcf9`: the M-3 candidate vectors and `(.*secret).*$` (M-4). Then re-review.

Files referenced:
- docs/TASK.md
- docs/issues/sec-19-static-redos-check-accepts-high-degree-polynomial-patterns.md
- docs/issues/sec-18-ci-only-checkov-closure-carries-asteval-and-ecdsa-advisories.md
- docs/issues/sec-1-static-redos-check-for-custom-regexes-is-a-heuristic.md
- docs/backlog/wi-18-decision-model-detector-as-a-cheap-l2-prefilter.md
- docs/architectures/interfaces-and-contract-rules.md (C-2 lines 306–444, C-11 lines 794–835)
- docker/generate-locks.py (lines 41–42, 68–92, 268, 292)
- ci/locks/.AGENTS.md
- corpus/redos.json (lines 5, 10)
- CHANGELOG.md (lines 205–229)
- <playground>/app/reports.py
- <playground>/app/dataset_run.py

---

## Round 2

- **Date:** 2026-12-03
- **Reviewer:** Task Reviewer (read-only subagent)
- **Artifact:** docs/TASK.md (659 lines)
- **Tree fingerprint (from the brief):** `1e6c18ea7bde`. I can't compute it myself. This reading is pinned to that state.
- **Verdict: APPROVED** (role status APPROVED WITH COMMENTS).
  - All round-1 BLOCKING and MAJOR items are closed. MINOR 4 and MINOR 11 are partly closed.
  - There are 9 new findings, all MINOR. Each is a short edit and none needs a re-review round. Under the standing rule they should still be fixed before ARCHITECTURE.

### Evidence used
- **Register scan r2:** 0 warn, 2 info. Both are literal uses: "Exactly" at line 519 is a count, and "head" at line 609 is the pull request head. All 9 detectors are live. The longest sentence is 29 words against a limit of 35.
- **Positional-ref resolver:** NOT RUN, no output was supplied. I checked both coordinates by hand: `docker/generate-locks.py:70` is the `TOOL_REQUIREMENTS` line, and `.github/workflows/ci.yml:619` is the checkov lock install.
- **Figures:** none.
- **Full regression:** NOT RUN (Analysis phase).
- **Your measurements file:** used as given.
- **Checked by reading:**
  - TASK 002 lists a tokenizer digest at `docs/tasks/task-002-v1-1-hardening.md` lines 143–144, so AC-6.3 can be met.
  - `corpus/rules.json` holds 42 `expected_findings`, which matches §2.3.
  - Both packs carry `version: "1.2.0"`, and no test pins it, so the AC-1.5 version bump is safe.

### Round-1 items

| Item | Status | Where now (TASK line) |
| --- | --- | --- |
| B-1 regeneration vs keep the lock | closed | D-7 228–231; AC-5.2 489; AC-5.6 498–500; UC-3 A1 331–336; §2.2 113–116; §3 183 |
| M-1 OQ-3 fallback | closed | D-8 232–235; AC-1.3 413; AC-1.5 419–423; UC-2 A1 310–311; AC-9.2 601; 658 |
| M-2 timing bar | closed | AC-4.4 458–465; AC-4.5 466–468; AC-4.6 469–475; AC-4.9 482–483 (see N-1 to N-3) |
| M-3 near-miss vectors | closed | AC-1.4 414–418; AC-2.2 428–429; AC-3.3 437–438; UC-1 A2 287–291; AC-9.2 599–600; §2.1 86–87. All new accepts return `ok=true` at `0efbcf9` (measurements lines 2–6, 10, 16) |
| M-4 group-wrap both directions | closed | AC-3.4 439–444; AC-3.5 445; §2.1 84–85 (see N-4) |
| M-5 transcript privacy | closed | AC-6.9 539–543; AC-6.10 544–547; AC-6.13 556–557; OQ-1 647; §2.3 146–147 |
| M-6 spike units and labels | closed | D-9 236–241; D-10 242–246; AC-6.1 507–510; AC-6.4 516–518; AC-6.5 519–522; AC-6.7 525–535; AC-6.8 536–538 (see N-7, N-8) |
| MINOR 1 `\|` escape, red-before-green | closed | 67–68; AC-4.3 455–456 |
| MINOR 2 13 of 16 timed | closed | 70–72 |
| MINOR 3 vector count | closed | AC-4.3 453–457 (16 + 10 + 2 = 28, total 136); AC-2.3 430–431 |
| MINOR 4 CI vs hand-back, timeout, mutants | **partly** | 469, 478 and 460 closed. AC-4.7 (476–477) still does not say "in each runtime" |
| MINOR 5 SEC-18 scope and triggers | closed | 104, 107–108, 491, 494–495 (2027-01-04 is a Monday) |
| MINOR 6 spend cap | closed | 151, 167, UC-4 A2 366–367, AC-6.11 548–550 |
| MINOR 7 Horizon download and digests | closed | UC-4 348–349; A4 370; AC-6.3 514–515 |
| MINOR 8 analysis script, playground dirs | closed | 152, 168–170, 555, 559–560 |
| MINOR 9 false-positive-rate ceiling wording | closed | 528 |
| MINOR 10 source (b) sections | closed | 132–135; D-11 247–254 |
| MINOR 11 D-4 wording, Horizon on (d) | **partly** | The operator is now quoted at 206–211. Lines 213–214 add "Horizon also scores source (d)" inside an operator decision whose quoted text says "run only through the local d1-2B". Mark that sentence as an analyst reading, or get the operator to confirm it |
| MINOR 12 §7 wording, WI-18 go-but-cut | closed | 617–624, 633–638, 611 |
| MINOR 13 R-08 error code, question | closed | AC-8.3 581–582; AC-8.4 583–586 |
| MINOR 14 CHANGELOG entry citation | closed | 215–217 |

### New findings

#### BLOCKING
None.

#### MAJOR
None.

#### MINOR
1. **N-1 (lines 461–462):** "A `2n` probe killed by the timeout meets the bar" lets a quadratic pattern through.
   - If the `n` probe takes 3 s, a quadratic `2n` probe (about 12 s) is killed at 10 s and passes, although its true ratio is 4.
   - A kill only proves a ratio of at least 6 when the `n` probe took at most 10 s / 6, about 1.6 s.
   - Fix: add "… meets the bar only when the `n` probe took at most 1.6 s".
2. **N-2 (lines 466–468 against 453–457):** AC-4.5 lets a pattern that misses the bar leave AC-1.1 to AC-3.2. AC-4.3 still fixes 16 reject vectors and a total of 136. Say what such a pattern's vector expects (stays as a reject listed in SEC-1, or becomes an accept vector) and that the counts change with it.
3. **N-3 (lines 473–475):** AC-4.6 reports the share of timed patterns that miss the bar but sets no limit. In TASK 002 the precedent rejected a round when 89 % of newly rejected patterns were not cubic (`docs/reviews/code-002-reviews.md`, 002-40 round 1). Add a ceiling, or route a share above X % to an operator decision before merge.
4. **N-4 (lines 440–443):** two problems in AC-3.4.
   - **Input range:** "each pattern of AC-1.1 to AC-3.3" also covers AC-1.3 (the 23 bundled rules) and AC-1.5 by numbering. Name the intended set: the literal patterns of AC-1.1, AC-1.2, AC-1.4 and AC-2.1 to AC-3.3.
   - **Design consequence:** the `(X)Y` split of `^.*(?:password|secret).*$` at X = `^.*` gives `(^.*)(?:password|secret).*$`. AC-3.4 requires it to be accepted. That means rule 4's "top-level branch that starts with `^`" must see through a leading group. This is sound but not measured. State it in AC-3.4 or §2.1 so the ARCHITECTURE delta plans for it.
5. **N-5 (lines 540–541 against 168–170):** AC-6.9 needs a local-only registry file for `CONFIG_PATH`. §2.4 covers changes to tracked files and the git-ignored directories, but not a new untracked file elsewhere in the playground tree. Say where the file lives (for example, outside the playground tree or in a git-ignored directory) and that it is derived from `config.yaml` at `4f88868`.
6. **N-6 (line 535):** "the false-positive rate per item and per window" can be misread as listing values for each transcript, which AC-6.10 forbids. Write "the item-level and window-level false-positive rates".
7. **N-7 (lines 536–538):** AC-6.8 says the threshold is chosen on `train` but gives no selection rule, and doesn't say whether Horizon gets the same treatment.
   - Fix: e.g., "the lowest threshold whose false-positive rate on (c) `train` is at most the ceiling of the AC-6.6 criterion; Horizon gets its threshold the same way".
   - Optionally note that (c) is EN/DE while (a), (b) and (d) are mostly RU.
8. **N-8 (line 520, with §2.3 line 134):** `canary_negatives` (18 items, mixed RU and EN) has no language field. The other (b) sections do: the section name, `pack`, or `doc.lang`. AC-6.5 ("asked in their own language") and the per-language metrics need a rule, for example "Cyrillic letters ⇒ RU, else EN".
9. **N-9 (lines 139–140):** the German stop-word regex quoted in the measurements file, `(und|die|der|nicht|ich|Sie|ist|das)`, has no word boundaries. "which", "under", "list" and "order" would match, so "33 of the first 100" is an upper bound. D-9 does not depend on the number. Add word boundaries to the regex and re-count, or describe the evidence qualitatively.

Plus the remaining parts of MINOR 4 (AC-4.7 "in each runtime") and MINOR 11 (how Horizon on (d) is attributed).

### Final recommendation
APPROVED for ARCHITECTURE. Have the analyst apply N-1 to N-9 and the two remaining parts of MINOR 4 and MINOR 11 in one edit pass. None changes scope or an operator decision, so another review round is not needed; a diff check by you is enough. Carry N-4's rule-4 consequence into the ARCHITECTURE delta brief.

Files referenced:
- docs/TASK.md
- docs/tasks/task-002-v1-1-hardening.md (lines 136–145)
- corpus/rules.json
- assets/rules/ru-core.yaml, assets/rules/en-core.yaml
- docs/reviews/code-002-reviews.md (002-40 round 1)
- <scratchpad>/task-003-r2-measurements.txt
- <scratchpad>/task-003-scan-r2.txt
