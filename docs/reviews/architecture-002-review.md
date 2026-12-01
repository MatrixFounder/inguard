# Architecture Review: TASK 002 (`v1-1-hardening`) — round 1

- **Date:** 2026-11-30
- **Reviewer:** Architecture Reviewer (read-only subagent)
- **Artifacts:** `docs/ARCHITECTURE.md` (Index Mode, 188 lines) and the ten chunks in `docs/architectures/`
- **Basis:** [TASK 002](../TASK.md), [task-002-review.md](task-002-review.md)
- **Tree fingerprint (quoted):** `7fc0ad064a15`, re-computed by the orchestrator on return: `7fc0ad064a15` (match)
- **Verdict:** **APPROVED WITH COMMENTS**, `has_critical_issues: false` — 0 BLOCKING, 1 MAJOR, 33 MINOR.

## Evidence

- Register scan (`--sections --terms docs/TASK.md`) on the index and 10 chunks: 11 × exit 0; 16 `[WARN]` findings, 15 in pre-existing prose, 1 in edited text (m-26).
- Figure lint: Figures 1 and 2 clean (0 error, 0 warn); render output not attached (Architect-reported pass, not ticked).
- Positional-reference resolver: not supplied to the reviewer; run by the orchestrator afterwards — `OK: 0 of 12 reference(s) … resolve against the working tree (12 pinned, not checked)`; 1 section ordinal not examined.
- Phase-gate regression (orchestrator): `npm test` 334/334, `pytest` 534 passed / 5 skipped, `run-parity` 907 vectors / 0 diffs.
- Orchestrator check of T2-OQ-6: `normalize("t́he") == "the"` in both runtimes; precomposed `í`/`ó` stay; `i⃝gnore` unchanged. Matches `python/inguard/normalize/__init__.py:301-312`.

## C-15 vs AC-8.4

Every AC-8.4 vector is met: U+2800/U+1680 (step 3), VT/FF/NEL (step 1, before `normalize` strips them as `Cc`), mark on a separator (kept by `normalize`, mapped by step 3), acute on every letter (precomposed letters fold in step 4; the nine letters without a precomposed acute already lose the standalone U+0301 in `normalize`), precomposed variant (step 4). Reverting C-15 fails the vectors. AC-8.3's premise is false; choosing neither OQ-6 option is within the Architect's authority; D-13 holds; the deviation is recorded in §11.

## MAJOR

- **M-1** (high / medium): the sidecar has no TLS listener and the shipped image binds `0.0.0.0` with a required token, so every networked client URL is `http://<non-loopback>`, which C-10 rejects without `allowInsecureHttp` — the insecure opt-in becomes the normal production path while §10.1 still says "internal HTTP only". Name the supported topologies: (a) same pod or host, loopback bind, `http://127.0.0.1`, no token; (b) TLS terminated by a proxy or service mesh, `https:` client URL; (c) `allowInsecureHttp` on a trusted network, token in clear. Update §10.1, the README guidance and the D-8 item in §11.

## MINOR

- **m-1** C-10 step 5: `httpx.URL(url).host` returns IPv6 without brackets; define the parser-agreement comparison per runtime.
- **m-2** C-15 step 4: say "full canonical decomposition (NFD)" (Python `unicodedata.decomposition()` is single-step); add a multi-mark letter vector (`ế`, `ǘ`).
- **m-3** C-15 step 3 / TS `scanRules`: an astral `Mn` after a space changes UTF-16 length; build `utf16ToCp` after steps 3 and 4, apply the steps to both EN targets (`view`, `folded`); add an astral-mark-on-separator vector.
- **m-4** C-11: `windowMeta` is checked only when present (`ts/src/detectors/judge.ts:399@e0226ef`).
- **m-5** C-14: the compile consumes the snapshot; snapshot/JCS failures return `deny` / `policy_invalid`, never throw, are not cached.
- **m-6** C-9 step 6: keep the `tokenizer_pin_disabled` event on the `create_app` (embedder) path.
- **m-7** C-2 / AD-13: define a delimiter-guarded group's leading and trailing sets as `D`'s set at that edge (the union would reject `^[a-z]+(?:-[a-z]+)*$`).
- **m-8** `security.md` §7.1: remove stale "strip URL userinfo" (any `@` is now a construction error).
- **m-9** `system-architecture.md` §3.3: stale npm `files` list; describe how `schemas/archive/` is excluded from the wheel and sdist.
- **m-10** C-15 step 3: drop U+2028/U+2029 (`normalize` already maps them to `\n`).
- **m-11** C-13 step 1: BOM rejection for policies comes from the character gate.
- **m-12** C-13: add a vector asserting both runtimes reject `a: 1\n%x: 2`.
- **m-13** §6.3 / AD-11: adopt a minimum release age (e.g. 7 days, whole checkov closure) or pin the previous release.
- **m-14** §10.2: exact cosign `--certificate-identity` (workflow at `refs/tags/v0.76.2`) or an anchored regexp; fallback for `.sig`/`.pem` releases.
- **m-15** state where the `ci/tools.sha256` digests come from (release checksum file cross-checked against the GitHub release asset digest).
- **m-16** §10.2 SBOM row: set the scanners explicitly so `--skip-db-update` on a cold cache cannot fail or download.
- **m-17** lock table vs `ci.yml`: the unicode job installs nothing today; 3.12 unicode entries missing under `dev-cp312`.
- **m-18** the pinned `python:3.12-slim@sha256:…` must be the multi-platform index digest.
- **m-19** checkov closure may not be binary-only; name a fallback.
- **m-20** prefix TASK 002 use-case ids (collide with TASK 001 ids).
- **m-21** §11: "Blocks:" fields for D-8/D-9; the three deviations from TASK text need operator acknowledgment or a TASK amendment.
- **m-22** ACs without an architectural home (AC-10.2, 11.9, 11.11, 11.14, 12.6, 12.7, AC-3.12 token clause) — say they are PLAN-level.
- **m-23** `detect` only forwards `maxUnits`; state what a non-judge detector does with an invalid value.
- **m-24** C-12 steps 1–2 happen at construction.
- **m-25** C-12 / §4.1: `policy_sha256` identifies the rubric only when the judge is built from the policy's rubric.
- **m-26** `functional-architecture.md:31-32`: split the edited 39-word sentence; rewrap.
- **m-27** index: "ten functional packages" lists eleven.
- **m-28** chunks skip a heading level (H1 → H3).
- **m-29** C-15 lint: add precomposed Latin letters and U+2028/U+2029 to `literal_not_in_folded_view`.
- **m-30** C-9 step 5: order of tokenizer vs model digest validation.
- **m-31** verify repository visibility (`license = "Proprietary"`). Orchestrator: verified `PUBLIC` via `gh repo view`.
- **m-32** README note that `localhost` is OS-resolved.
- **m-33** README: generate the token from a cryptographic random source.
- **m-34** CHANGELOG: mapping every transport `ValueError` to `judge_invalid` also catches non-parse errors.

## Decisions on the merits

Agrees with T2-OQ-1, T2-OQ-3, T2-OQ-5, T2-OQ-6 (subject to m-2, m-3), T2-OQ-7 (subject to m-25), T2-OQ-8 (subject to m-5), T2-OQ-2 names. Index-Mode split correct: no lost content, anchors and links resolve, porting map still parsed by `parity.test.mjs`.

## Operator confirmations (recorded by the orchestrator, 2026-11-30)

D-8 confirmed (static URL defects are construction errors); D-9 confirmed (SEC-13 → `mitigated`); T2-OQ-3 confirmed (reject every `%` directive); T2-OQ-2 names accepted as proposed; T2-OQ-4: the operator approves the `wi63-v2` RU and EN `{{MAX_UNITS}}` line in the pull request (examples for N = 1, 2, 5 in the PR description) before merge.

## Fold-in (2026-11-30)

The Architect folded M-1 and m-1..m-34 without a further review round (verdict was APPROVED WITH
COMMENTS). Register scan on the index and 10 chunks: 11 × exit 0, 15 `[WARN]` all in pre-existing
prose; figure lint 0/0. Phase-boundary gate (orchestrator): `npm test` 334/334, `pytest` 534 passed /
5 skipped, `run-parity` 907 vectors / 0 diffs, ledger contract check in sync.

## Amendment (2026-12-01, from the Task 002-03 code review)

The 002-03 code review reproduced cross-runtime divergences in rule C-10 (Node v24, httpx 0.29.0):
TAB/LF/CR (stripped by WHATWG, rejected by httpx), the expanded IPv6 loopback form, port 99999,
a space in the host, an empty host, and U+3000 in the path. The Architect amended C-10 so the raw
grammar decides every static defect (S1–S10, one named class `URL_BAD_CHARS`, S8 port grammar, S10
remote `http:` the only waivable defect) and the runtime parser only confirms loopback (step 7);
only boolean `true` waives S10; C-11 `maxTokens` is a positive safe integer. D-8 is unchanged. AD-1
and the functional-architecture URL bullet follow. No further review round: the change narrows the
rule toward D-8 and is pinned by isolating corpus vectors in Task 002-03.

## Amendment 2 (2026-12-01, from the Task 002-03 code review, round 2)

Round 2 found hosts that pass S1–S8 while the two parsers disagree (`127.0.0.01`, `0177.0.0.1`,
`1.2.3.4.5`, `999999999999`, `1.2.3.0x100`, `xn--` labels), an S9 text that claimed no isolating
vector, and an S4 recipe masked by S7. The Architect amended S7: no empty label; no `xn--` label;
a host whose last label starts with a digit or `0x` must be a canonical dotted quad; an unterminated
`[` is S7; S7 is not waived by the opt-in. S9's isolating vector is `https://[1::2::3]`; S4's puts the
backslash in the path. The classifier module owns the whole rule including the strict opt-in type
(TS `unknown`, Python `object`). Evidence (Architect's seeded fuzz): 58,477 unbracketed and 35,740
bracketed hosts, no accept/reject or host-text difference between Node 24 `new URL` and httpx 0.29.

## Amendment 3 (2026-12-01, from the Task 002-06 code review)

The 002-06 review measured rule-pack inputs where C-13 left the L-1 differential open: NEL/LS/PS
(PyYAML line breaks, not `yaml` line breaks) before a directive, and a `U+FEFF` at a later line
start. The Architect amended C-13: a space is `U+0020` / `U+0009` only; lines still split on the
three ASCII breaks; `U+0085`, `U+2028`, `U+2029` or a non-leading `U+FEFF` where the gate could miss
a directive is a reject; the stale "vectors do not cover" line for `a: 1\n%x: 2` is fixed. The
vectors are carried into Task 002-18.

## Amendment 4 (2026-12-01, from the Task 002-06 code review, round 2)

Round 2 found that the two YAML libraries split lines differently across the whole document, so a
leading-run rule cannot close the L-1 differential for rule packs (`--- # c<NEL>%TAG …`; a raw
NEL or LS inside a double-quoted `pattern` or `description` folds to a space in PyYAML only). The
Architect added Gate A for rule packs (the policy character set: `U+0085`, `U+2028`, `U+2029`
anywhere, `U+FEFF` except as the first code point), run before Gate B (the directive gate), and
removed the amendment-3 exotic-break sub-rules as unreachable. AD-3 records the rejected
alternative (split lines on the exotic breaks) and that L-1 closes only with both gates.

## Amendment 5 (2026-12-01, from the Task 002-08 code review)

The 002-08 review found that S9's "both parsers throw on the same inputs" fails for length: httpx
0.29 caps URLs at 65,536 characters and WHATWG does not. The Architect added S11: a URL above
`MAX_DETECTOR_URL_CODE_POINTS = 2048` code points is a static defect, checked first (step 0) so it
also bounds every later step; code points are counted natively in both runtimes. The review also
showed TS treating JSON `null` as a construction error where Python treats `None` as absent; the
Architect decided that TS `null` means absent for `allowInsecureHttp` and `expectedModelSha256`.
AD-1 records both, with rejected alternatives.

## Amendment 6 (2026-12-01, operator rule "close new issues now")

L-11 (explicit YAML tags load to different values in TS and Python) — the Architect added Gate C to
C-13: any explicit tag on any node of a policy or rule-pack text is rejected, detected on the parsed
node tree in both runtimes (checked against PyYAML and `yaml`: tags are reported only when
explicit; a raw `!` in text never triggers). SEC-11 residual from the 002-16 review — C-15 step 1
now also maps U+001C..U+001F (Python `isspace`, stripped as `Cc` by `normalize`). A step-1
character inside a word splitting it is recorded as conforming. Implementation is carried into
Tasks 002-18 (Gate C, L-11 closes there) and 002-17 (step-1 extension).

## Amendment 7 (2026-12-01, orchestrator clarification from the Task 002-12 review)

C-11 gains four clarifications, each pinned by tests and vectors in Task 002-12: (1) TS treats a
sparse `findings` / `windowMeta` array as malformed; (2) integer fields of a finding follow the
schema's integer semantics, so Python accepts a finite integer-valued `float` and converts it to
`int` (a JSON `0.0` is `0` in TS; the round-2 review found Python rejecting it, N-1); (3) `detect`
returns the validated snapshot, not the consumer's object (m-3); (4) every judge-side and
prefilter-side error source in `runGuard` is the sanitized `detect` source, so an off-pattern id
keeps the audit rows (M-2). No contract value changes.

## Amendment 8 (2026-12-01, orchestrator clarification from Q-14)

The ReDoS lint norm states how the per-rule probe budget is measured: `REDOS_PROBE_MS = 50` is CPU
time of the probe child (Node `process.cpuUsage`, Python `time.process_time`); the
`START_ALLOWANCE_MS = 2000` outer kill stays wall-clock. Before, the worker timed each rule on a
wall clock, and under load (56 CPU burners plus parallel lint loops) clean bundled rules were
rejected with `redos_probe_exceeded` (TS 6 of 96 runs, Python 8 of 8). CI gate 4 runs the lint,
so this was a product defect. No constant changes; catastrophic fixtures stay rejected (R-13
"same safety"). Implemented in Task 002-17's fix round.

