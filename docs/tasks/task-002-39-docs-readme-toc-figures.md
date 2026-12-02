# Task 002-39: README Table of Contents and How-It-Works Figures

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-15

<!-- contract:goal -->

## Task Goal

Give `README.md` a table of contents that a test keeps in sync with the headings, and a
`## How it works` section with two Mermaid figures: the request path of `runGuard` / `run_guard`,
and the helpers around the consumer's LLM call.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/test/readme.test.mjs` — the table-of-contents sync test (AC-15.2) and the identifier test
  of AC-15.6.

### Changes in Existing Files

#### File: `README.md`

- **Table of contents (AC-15.1).** It is placed after the line that starts `Requirements:` and
  before `## Install`. It lists every `##` and `###` heading outside fenced blocks, in document
  order: `##` entries at the first level, `###` entries nested under their `##`. Each entry is a
  link to the GitHub anchor of its heading. The `## How it works` section of this task is listed
  too.
- **`## How it works` (AC-15.3), directly after the table of contents.** It contains, in this
  order:
  1. Figure 1, the request path of `runGuard` / `run_guard` (AC-15.4).
     - The stage list and its order are read from `ts/src/core/runGuard.ts` and
       `python/inguard/core/run_guard.py`, not from this task. The expected outline is: input
       document and policy; policy resolution; normalization; L1 deterministic rules; windows;
       classifier prefilter (optional, served by the sidecar); LLM judge (optional); span
       verification; severity and decision; audit rows.
     - The decision node shows the five actions `pass`, `audit`, `mark`, `hold`, `stop`.
     - One edge shows the fail-closed path: a detector, tokenizer or configuration error ends in
       `hold` with the shipped policy (`on_detector_error: hold`).
     - The audit rows are labelled text-free.
  2. One line per stage of figure 1, each with a link to the README section that documents the
     stage (AC-15.7).
  3. Figure 2, the helpers around the consumer's own LLM call (AC-15.5): untrusted input; nonce
     fencing; the consumer's LLM call; `checkOutput` on the model output; secret redaction; the
     tool policy deciding a tool call. The sidecar is drawn as a separate process, on the same
     host or remote, that serves the classifier prefilter of figure 1.
  4. One line per helper of figure 2, each with a link to its README section (AC-15.7).
- **Figure rules (AC-15.6).** Load the `mermaid-authoring-guidelines` skill before drawing. Each
  figure follows the skill:
  - the figure type the skill chooses;
  - `accTitle` and `accDescr`;
  - a legend for every node and edge kind used;
  - the skill's layout and fidelity checks;
  - a clean run of `lint_mermaid.py`. Use no fill or text colour that is unreadable on the GitHub light or dark theme. Every
  name written in code style in a figure or its lines is a real export of `ts/src` or
  `python/inguard`.
- **Width and register (AC-15.7).** New text keeps the README line width of AC-11.7. A run of
  `.claude/skills/artifact-formalizer/scripts/scan_register.py README.md` reports no `warn` for the
  new text.

#### File: `ts/test/.AGENTS.md`

- Describe `readme.test.mjs`.

### Component Integration

Task 002-37 rewrites README sections before this task runs, so the table of contents is built
over the final headings. Task 002-38 runs the release gate after this task.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** on the pull request head, GitHub renders both figures (checked on the PR's
   rendered `README.md`; the result goes into the PR description).

### Unit Tests

1. **TC-UNIT-01 (AC-15.2):** `readme.test.mjs` derives the `##` and `###` headings outside fenced
   blocks and their GitHub anchors (lowercase; characters other than letters, digits, spaces,
   `-` and `_` removed; spaces to hyphens; a `-1`, `-2` suffix for repeats). It
   asserts that the table of contents lists exactly those entries in that order and nesting.
   Mutants: a heading added without an entry, an entry for a removed heading, two entries
   swapped, and a wrong anchor each fail the test.
2. **TC-UNIT-02 (AC-15.6):** every code-style name inside the two `mermaid` blocks and their
   explanation lines resolves to an export of `ts/src` (the package entry points) or to a name
   in `python/inguard`. A renamed identifier fails the test.
3. **TC-UNIT-03 (AC-15.3, AC-15.6):** the `## How it works` section holds exactly two `mermaid`
   blocks, and each block contains `accTitle` and `accDescr`.
4. **TC-UNIT-04 (AC-15.6):** `lint_mermaid.py` exits `0` on each figure (run in the developer's
   check and recorded in the hand-back; the test does not depend on that script).

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-15.1: the table of contents lists every `##` and `###` heading with its anchor.
- [ ] AC-15.2: `readme.test.mjs` keeps the table of contents in sync, with the mutants above.
- [ ] AC-15.3, AC-15.4, AC-15.5: the two figures show the request path and the helpers, with the
  stages read from the code.
- [ ] AC-15.6: skill rules, legends, `lint_mermaid.py`, and real identifiers.
- [ ] AC-15.7: explanation lines with links, line width, and register scan.
- [ ] Full regression passes.

## Notes

`[DOCUMENTATION]` task, added by the operator on 2026-12-02. It changes only `README.md`, one
test file and `ts/test/.AGENTS.md`.
