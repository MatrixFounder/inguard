# Task 003-01: ReDoS Sweep Tool

## Use Case Connection

- UC-2: Maintainer merges a change under CI (the evidence of the rule C-2 change)
- RTM: R-04
- Acceptance criteria: AC-4.4 (the bar and its inputs); the generator of AC-4.6; the speed mode
  of AC-4.8. Task 003-05 produces the evidence of AC-4.5, AC-4.6, AC-4.8 and AC-4.10 with this tool.

<!-- contract:goal -->

## Task Goal

Add the ReDoS Sweep Tool of system-architecture §3.3 so that the evidence of AC-4.4 to AC-4.10
comes from one committed command.

<!-- contract:changes -->

## Changes Description

Source of the design: system-architecture §3.3, component "ReDoS Sweep Tool"; TASK AC-4.4;
AD-14, "Timing method" and "Check speed".

### New Files

- `scripts/redos_sweep.py` — Python 3.12 or later, standard library only. Run it with
  `.venv/bin/python`. Three subcommands. Output: JSON lines on standard output; progress on
  standard error.
- `scripts/redos-verdicts.mjs` — Node built-ins only.
  - Reads JSON lines `{"id", "pattern"}` on standard input.
  - Writes one line `{"id", "ok", "reason", "check_ms"}` per input line.
  - Calls `checkRegexSafety` of `<dist>/esm/_redos.js`.
  - Option `--dist DIR`, default `dist` of this checkout. The base build of AC-4.8 uses it.
  - `check_ms` is the time of the first call of the pattern in that process. The checker is
    warmed with one unrelated pattern first.

### Subcommand `sample` (AC-4.6 generator, verdict lists)

Command: `.venv/bin/python scripts/redos_sweep.py sample [--seed N] [--count N] [--base REV]`.

1. `DEFAULT_SEED` and `DEFAULT_COUNT = 30000` are constants of the file. The generator uses
   `random.Random(seed)` only.
2. Building blocks:
   - the alphabet `a`, `b`, `-`, `x` of the AD-14 samples;
   - classes over it (`[ab]`, `[a-]`, `[^a]`), `.`, `\S`, `\s`;
   - non-capturing and capturing groups, alternation;
   - the quantifiers `?`, `*`, `+`, `{m,n}` with bounds up to 40, and lazy forms;
   - lookaheads, `^`, `$`, and a required tail character `!`.
3. Patterns are 3 to 40 code points long. The run emits at least `--count` distinct patterns.
4. Per pattern, three verdicts `{"ok", "reason"}`:
   - `base_py`: Python at `--base` (default `0efbcf9`). The tool extracts the base tree with
     `git archive <base> python/inguard | tar -x -C <tmp>` and evaluates in a child
     `python -I` whose `sys.path` starts with `<tmp>/python`;
   - `work_py`: Python of the work tree;
   - `work_ts`: TS of the work tree through `redos-verdicts.mjs` (run `npm run build` first).
5. The last line is `{"summary": {...}}` with these counts:
   - `patterns`, `valid` (no first-pass dialect reject in `work_py`);
   - `base_accept_work_reject` (the over-rejected list);
   - `base_reject_work_accept` (the loosened list);
   - `runtime_diff` (`work_py` differs from `work_ts` in `ok` or `reason`).
6. Option `--list over|loose|diff` prints only the patterns of one list.

### Subcommand `time` (AC-4.4 bar)

Command: `.venv/bin/python scripts/redos_sweep.py time --patterns FILE [--subset N --seed S]
[--runtime py|node|both]`.

1. Input: JSON lines `{"id", "pattern"}`. `--subset N --seed S` times a seeded subset of N lines.
2. Input generator, modelled on `buildPatternProbes` of `ts/src/rules/index.ts`:
   - a pump unit per repeat with an upper bound above 1: the shortest string of its body; one
     unit per alternation branch;
   - a candidate per path: the shortest strings of the required elements as prefix and
     separators, a pump of `n` units for each open repeat, for one repeat, or for one pair;
   - the failing suffix: drop the last code point of the final required element, then append a
     line feed and a character that occurs nowhere in the pattern;
   - further candidates repeat one unit of the pattern (a body, a branch, a literal run), alone
     and in pairs, and a variant that doubles the open repeats inside a group unit.
3. Ranking: a stage 1 probe at `n = 256` ranks at most 24 candidates. A probe at `n = 128`
   re-ranks the best eight. Stage 2 takes the best four.
4. Stage 2 doubles `n` from 16 until the `2n` probe takes at least 100 ms. It stops at the first
   candidate that meets the bar. The input cap is 65,536 code points.
5. Probes:
   - one child process per probe, one probe at a time, never in parallel;
   - kill timeout 10 s;
   - CPython: `python -I` compiles with `compile_portable_ecma_regex` of the work tree;
   - V8: `node --no-regexp-tier-up` compiles the pattern as the `lintRulePack` probe of
     `ts/src/rules/index.ts` does. The flag keeps both probes of a pair in native code: without
     it, V8 interprets the first match of a subject under 1,000 characters (code review of this
     task, round 1).
6. Bar: the `2n` time divided by the `n` time is at least 6 in one runtime. A killed `2n` probe
   meets the bar only when the `n` probe took at most 1.6 s.
   A candidate whose probe at `n = 16` is killed meets the bar; its `2n` probe is skipped (code
   review of this task, round 2).
7. Outcomes per pattern: `meets`, `miss` (a candidate reached 100 ms, none meets) and
   `not_measured` (every `2n` probe stays under 100 ms at the cap).
8. Output per pattern: `id`, `pattern`, `outcome`, and per runtime the best candidate, `n`,
   `t_n_ms`, `t_2n_ms`, `ratio` and `killed`.

### Witness table (AC-4.4, hand-built inputs)

`WITNESSES` in `redos_sweep.py` maps a pattern to a list of `(prefix, pump, suffix)` triples. A
witness counts like a generated candidate. Each entry carries a comment that names the rule of
C-2, the AD-14 line or the TASK criterion that states it. Minimum content:

- the two walk-stop vectors of C-2 rule 10: pump `-x` + `a`×16, suffix `#`;
- `(?:ab)+a(?:ba)+!` on `(ab)^k a` (C-2 rule 6, trace);
- `(?:ba)+(?:b?a|z)(?:ba)+!` on `(ba)^k` (C-2 rule 6, nullable part);
- `a*(?:a*b|c)` on `a` repeated (C-2 rule 8, trace);
- `(?:[ab]b+)?b+$` on `b` repeated (C-2 rule 9, trace);
- `.*(?:password|secret).*$` on `secret` repeated (C-2 rule 2, trace).

### Subcommand `speed` (AC-4.8)

Command: `.venv/bin/python scripts/redos_sweep.py speed --sample FILE --base REV --base-dist DIR`.

1. `FILE` is the output of `sample`. The run times the whole sample in each runtime, base and
   work tree, in one run on the same host.
2. Base TS uses `redos-verdicts.mjs --dist DIR`. `DIR` is the `dist` of a `0efbcf9` build in a git
   worktree outside the repository: `git worktree add --detach <dir> 0efbcf9`, then `npm ci` and
   `npm run build` there.
3. The run also times these patterns, best of five fresh processes each, in each runtime:
   - the 511-code-point SEC-19 pattern (`SEC19_GROUPS_36` of `ts/test/canonical-redos.test.mjs`);
   - each crafted pattern of the AD-14 check-speed table, built in code from its row.
4. Output: per runtime, the base and work times of the sample and their ratio; per crafted
   pattern, its code points and its time.

#### File: `scripts/.AGENTS.md`

- Add `[redos_sweep.py]` and `[redos-verdicts.mjs]`: purpose, the three subcommands, the bar,
  the witness table, "no CI job runs it", and the base-build recipe.

### Component Integration

The tool reads `python/inguard/_redos.py`, `dist/esm/_redos.js` and `compile_portable_ecma_regex`.
It changes no library file. No CI job and no test runs it.

## Execution Sequence

1. Write `redos-verdicts.mjs`. Check it on the 108 vectors of `corpus/redos.json`: every `ok`
   equals `expected_safe`.
2. Write `sample`. Run it with `--count 30000 --base HEAD` on a clean work tree.
3. Write `time` and the witness table. Run it on the 21 patterns of TASK §2.1 and D-13.
4. Write `speed`. Run it once against the base build.
5. Update `scripts/.AGENTS.md`.

<!-- contract:tests -->

## Test Cases

No CI test runs the tool (system-architecture §3.3). The checks below run by hand, and the
hand-back quotes their output.

### End-to-end Tests

1. **TC-E2E-01:** `redos-verdicts.mjs` over `corpus/redos.json` → 108 of 108 `ok` values equal
   `expected_safe`; fails when one differs.
2. **TC-E2E-02:** `sample --count 30000 --base HEAD` on a clean work tree → `patterns >= 30000`,
   `base_accept_work_reject = 0` and `base_reject_work_accept = 0`.
   - `runtime_diff = 0` holds when both runtimes carry the same rule set: before Task 003-03
     merges, or after Task 003-04 merges.
   - Between those two merges the hand-back reports the count, and Task 003-05 repeats the check.
3. **TC-E2E-03:** `time` on the 16 patterns of TASK §2.1 and the 5 shapes of D-13, `--runtime both`
   → each `meets`. AD-14 reports 21 of 21. A `miss` or `not_measured` is listed with its timings.
4. **TC-E2E-04:** `time` on `[a-z]+-[0-9]+` and `.*secret.*` → neither meets the bar.
5. **TC-E2E-05:** two runs of `sample` with the same seed → byte-identical output.

### Unit Tests

None committed. The tool is evidence tooling outside every package and CI job.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-4.4: the bar, the 10 s kill, the 1.6 s kill rule, the kill at `n = 16`, the 100 ms floor,
  the input cap and the three outcomes follow this file and system-architecture §3.3.
- [x] AC-4.6, generator part: `sample` emits at least 30,000 distinct patterns from a fixed seed
  (TC-E2E-02, TC-E2E-05).
- [x] TC-E2E-01 to TC-E2E-05 output is in the hand-back.
- [x] `scripts/.AGENTS.md` names both files. Full regression passes.

## Hand-back Evidence

- The output of TC-E2E-01 to TC-E2E-05, with the seed and the run time of each.
- The `speed` output of step 4 (base build only at this point).
- The worktree command and its directory, outside the repository.

## Notes

`[TOOLING]`, single task (PLAN rule 1). Task 003-05 runs every subcommand against the changed
rules. The option `--dist` is a plan-level addition to the component text (PLAN rule 11).
