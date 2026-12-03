# Architecture Review: TASK 002 (`v1-1-hardening`) — round 1

- **Date:** 2026-11-30
- **Reviewer:** Architecture Reviewer (read-only subagent)
- **Artifacts:** `docs/ARCHITECTURE.md` (Index Mode, 188 lines) and the ten chunks in `docs/architectures/`
- **Basis:** [TASK 002](../tasks/task-002-v1-1-hardening.md), [task-002-review.md](task-002-review.md)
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
- **m-26** `functional-architecture.md:31-32@44e3ed9`: split the edited 39-word sentence; rewrap.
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


## Amendment 9 (2026-12-01, operator rule "close new issues now"; L-12)

L-12 (YAML texts outside the C-13 gates load differently in TS and Python) — the Architect
amended rule C-13 and AD-3 so that the two loaders accept and reject the same texts by
construction. The method follows amendments 3, 4 and 6: decide on raw text or on the parsed
tree, reject rather than normalise, one shared vector set. The amendment is a rule change (a
widened Gate A, a new Gate D), not a redesign; Gates B and C are unchanged.

**Evidence.** A differential compared `yaml` 2.9.1 with PyYAML 6.0.4, each behind Gates A, B, C
as built in the Task 002-18 worktree (read-only).

- Packs: `parseDocument` with the failsafe schema against `SafeLoader` without implicit
  resolvers. Policies: the core schema against the policy loader's YAML 1.2 loader.
- Compared: accept or reject and, when both accept, the value (strings as code point lists, so
  a surrogate pair is not hidden).
- Generators (91,473 texts): 5,726 templates, made of 83 inserted strings in 50 placements
  (every C0 control, DEL, C1, `U+2028`, `U+2029`, `U+FEFF`, `U+FFFE`, `U+FFFF`, lone
  surrogates, Unicode spaces, CR / CRLF / `\n\r` combinations), 47 column-0 tokens in 33
  quoted, flow, block and plain contexts, 21 line-break variants and the four bundled assets;
  147 hand-picked structure cases and 15,600 mutations of six seeds (four hand-written, two
  bundled packs); 40,000 random nested documents; 30,000 block-scalar documents.
- Held-out runs with fresh seeds: 42,947 and 48,547 texts.
- The reference implementations of the new rules for both runtimes were written in the
  architect's scratch space (not in the repository).

| Set | Texts | Raw libraries differ | Gates A, B, C as built, rule packs | same, policies | New rules, rule packs | new rules, policies |
| --- | --- | --- | --- | --- | --- | --- |
| first four generators | 91,473 | 6,627 | 5,283 | 1,696 | 0 | 0 |
| fresh seed 99 | 42,947 | 2,468 | 1,110 | 410 | 0 (3 before D1(c)) | 0 |
| fresh seed 4242 | 48,547 | not run | 1,311 | 601 | 0 | 0 |

The fresh-seed run of seed 99 found one class the first rule set missed (a `#` directly after a
closing quote or an empty flow collection: `yaml` raises, PyYAML starts a comment); it became
D1(c) and D2's last clause, and the seed-4242 run was generated after that and is a true
held-out result. The 78 existing vectors keep their outcome in both runtimes except five
(below); the 148 new vectors agree with the reference in both runtimes, and every new accept
vector loads in both current loaders (55 of the 148 vectors already load differently today).

**Classes** (count = texts that differ again over the 91,473 set when only that rule is switched
off; counts overlap):

| Class | Divergence | Rule | Count |
| --- | --- | --- | --- |
| controls, DEL, C1, `U+FFFE`, `U+FFFF`, NUL | PyYAML's reader rejects, `yaml` accepts | A1 | 1,392 |
| TAB | accepted by `yaml` in places PyYAML raises, and the reverse (25 of 50 placements) | A1 | 143 |
| bare CR | different line model | A1 | 79 |
| lone surrogate, raw | PyYAML rejects, `yaml` accepts | A1 | 40 |
| `\uD800..DFFF` and `\U0000D800..DFFF` escapes | `\ud83d\ude00` is 1 code point in TS and 2 lone surrogates in Python | A2 | value-level; pinned by vectors |
| a line starting `?` or `:` | `? x` is `null` in TS and `""` in Python; `: x` and `h\n  : v` load in TS only; collection keys | A3 | 153 |
| multi-line quoted scalar | `yaml` needs deeper indentation; the folding of `\` + blank line differs; `---`, `...`, `%x`, `#` at column 0 inside | D1(a) | 859 |
| escaped or doubled closing quote at a lexer cut | `yaml` loads `"1.0.0\"` as a closed scalar, PyYAML reads on to the next quote | D1(b) | vector `reject-dq-escaped-closing-quote` |
| `#` right after a quoted scalar or `[]` / `{}` | `yaml` raises, PyYAML opens a comment | D1(c), D2 | 3 (fresh seed) |
| non-empty or multi-line flow collection | PyYAML reads every `?` and a leading `:` as indicators; `{x}` is `null` vs `""`; indentation | D2 | 57 |
| collection as a key (`[]: x`) | `yaml` stringifies, PyYAML raises `TypeError` (not a `YAMLError`) | D3 | vector |
| block scalar | indentation indicator, whitespace-only and `#` lines, `...` lines, a missing final LF at the end of the text | D4 | 287 |
| anchor, alias | anchor-name alphabet; `yaml` stops at 100 aliases, PyYAML does not | D5 | 10 |

**Document markers.** `---` and `...` at column 0 inside a quoted scalar were the L-12 report's
example; D1 (no multi-line quoted scalar) removes them. A `...` line is rejected outright (A4):
it was needed for the review finding M-1 (see Review additions). A single leading `---` stays;
a later `---` is a second document, which both libraries reject (`MULTIPLE_DOCS`,
`ComposerError`).

**Review additions (Task 002-18 code review, same day).** Six classes the generators had not
reached, each closed and each with vectors; the differential was re-run with them (88 review-class
texts: 0 differences after, 34 for packs and 17 for policies before, excluding harness-only depth
caps) and the three full sets again (182,967 texts, both kinds: 0).

| Finding | Divergence | Rule |
| --- | --- | --- |
| B-1 | `# c\rX\n%FOO\n---\n<pack>` (and `%YAML`, `%TAG`, `# c\r---`, `# c\rkey: v` forms): Gate B split on a bare CR, `yaml` does not; TS loads, Python rejects | A1 rejects a bare CR (confirmed); Gate B's line model is now LF and CRLF only |
| M-1 | a directive after `...` with no document (`<pack>...\n%FOO\n`, `%YAML 1.1`, `%YAML 1.2`, `%TAG`, `# c\n%FOO`, `%FOO\n...`, `%FOO\n# c`; same for policies): TS loads, Python rejects; `...\n...\n` raises in TS only | new A4: reject every `...` line (a `%`-anywhere rule closes M-1 but not `...\n...`) |
| B-3 | empty verbatim tag `!<>`: `yaml` composes it with no tag and no error; PyYAML raises | Gate C in TS uses lexer tokens (`CST.tokenType(s) === 'tag'`), packs and policies; verified identical to the node-tag test on every other tagged and untagged form of the differential |
| alias cap | `yaml` stops at 100 aliases, PyYAML does not | D5 (no anchors, no aliases) confirmed; vector with 101 aliases |
| deep nesting | 1,000 nested `[`: Python `RecursionError`, TS `RangeError`; 1,000 nested `- ` loads in TS, not in Python | D2 on events rejects `[[` at the first child; new D6 caps collection depth at 64 (64 accepted, 65 rejected, both runtimes); Python evaluates Gate D on `yaml.parse` events before composing and maps `RecursionError`, `TypeError` and every other non-`YAMLError` to `ValueError` / `policy_invalid` |
| B-2 | a file with two byte-order marks: TS `TextDecoder` (`ignoreBOM: false`) strips one before Gate A, Python keeps both | file loaders decode without stripping (`ignoreBOM: true`); Gate A strips exactly one; two path-based runner tests |

Vector additions (43, ids in C-13): `reject-bare-cr-directive-*` (6), `reject-after-doc-end-*`,
`reject-doc-end-marker-only`, `reject-doc-end-marker-twice` (pack 10, policy 4),
`reject-tag-empty-verbatim-*` (pack 9, policy 5), `accept-empty-verbatim-text-in-quoted`,
`accept-empty-verbatim-text-in-comment`, `reject-alias-over-cap`, `reject-flow-depth-*`,
`reject-block-depth-*` (pack 4, policy 2). The corpus goes from 78 to 226 vectors (148 new:
116 rule-pack, 32 policy; 26 accept, 122 reject).

**Decisions.**

1. Gate A is widened, not a new gate: A1 is the policy character gate (every C0 control including
   TAB, DEL, C1, `U+2028`, `U+2029`, `U+FFFE`, `U+FFFF`, bare CR, non-leading `U+FEFF`) plus
   unpaired surrogates, and is now also the rule-pack gate; A2 and A3 are raw-text rules. TAB is
   rejected everywhere: allowing it inside scalars needs scalar extents and still diverged on 25
   of 50 placements. A CRLF stays valid (the line model both libraries share).
2. A new Gate D on the parsed tree for the rules that need extents: D1 one-line, closed quoted
   scalars not followed by `#`; D2 only empty one-line flow collections; D3 keys are scalars;
   D4 no block scalars; D5 no anchors or aliases (the policy loader already had D5).
3. Order: A, B, parse, C, D. Error kinds do not change: `PolicyError` / `policy_invalid`;
   `RangeError` (TS) / `ValueError` (Python). Policy JSON text (first non-space code point `{`)
   skips Gate A and Gate D as before.
4. Rejected, each recorded in C-13 and AD-3: reject only the L-12 characters; emulate either
   parser's indentation rule; reject flow collections that hold `?` or a leading `:` only; map
   `null` to `""` or append a final line break (normalising); keep anchors in rule packs.

**Bundled assets.** `assets/rules/en-core.yaml`, `ru-core.yaml`, `assets/policies/default-v1.yaml`
and `eval/stop-eval-policy.yaml` (in the Task 002-18 worktree) hold no TAB and no CR (grep), no
multi-line quoted scalar, no block scalar, no anchor or alias, no tag, no empty plain scalar
(PyYAML events); the policy assets hold two empty flow collections each (`protected: []`,
`allow_prefixes: []`). All four load unchanged under the reference gates in both runtimes and
both kinds. JSON policy text is unaffected.

**Corpus.** `corpus/yaml_directives.json` goes from 78 to 226 vectors (148 new: 116 rule-pack, 32
policy; 26 accept, 122 reject). The vector the Task 002-18 developer dropped
(`\t\n# c\n---\n<pack>`) is now a reject (`rule_pack:reject-tab-lead-comment-doc`). Five existing
accept vectors become reject and are renamed: `rule_pack:accept-block-scalar-percent`,
`rule_pack:accept-block-scalar-tag-line`, `rule_pack:accept-anchor-on-scalar`,
`policy:accept-block-scalar-percent`, `policy:accept-block-scalar-tag-line`. The other 73
existing vectors keep their outcome. The parity runner's pinned count changes to 226.

**Consequences.**

- Behaviour change for consumers (in both runtimes, same error kinds): a rule pack or YAML
  policy with a TAB, a multi-line quoted scalar, a non-empty flow collection (`[a, b]`,
  `{k: v}`), a block scalar, an anchor, an explicit key, or a `\ud83d\ude00` escape is
  rejected. A rule pack written as one JSON object is rejected (rule packs are YAML only). The
  policy JSON form keeps all of that syntax. This is a v1.1 behaviour change on tightly
  scoped, rare inputs; the README (Task 002-37) lists the rewrites: block list, one-line quoted
  string, `\t` or `\U0001F600` in a double-quoted scalar.
- SEC-11 (normalisation residual, C-15) is not affected. The YAML differential row L-1 in
  `docs/architectures/security.md` ("One directive gate in both runtimes") should read
  "character, directive, tag and structure gates (rule C-13)"; the policy-loader paragraph of
  `docs/architectures/functional-architecture.md` (character gate list, anchors and aliases) is
  a subset of the new Gate A / Gate D and should point at C-13. The orchestrator carries both.
- README (Task 002-37): error wording stays runtime-specific; add the accepted-syntax subset
  (one-line scalars, block mappings and sequences, empty `[]` / `{}`, comments) and the
  rewrites above.
- Implementation (Task 002-18 fix round): A1 to A3 in `_yaml_gate`, a Gate D function in each
  runtime that reuses the Gate C parse (TS: the visited document; Python: the `yaml.parse`
  events, one pass for C and D), the vector list in C-13, and a re-run of the differential. The
  developer's re-run must show 0 over the generated sets; a new difference becomes a D rule or
  a vector, not a normalisation.

**Residual.** After the amendment the reference implementation shows 0 differences over
182,967 generated texts (rule packs and policies), 88 review-class texts and all 226 vectors. Limit: the set
is generated, not exhaustive; a text outside its reach (very long documents, keys near 1,024
characters, deep nesting) can still expose a new difference. A2 and A3 are raw rules and
over-reject by design (a `\ud800` text inside a single-quoted scalar; a plain continuation
line that starts with `? `).

**Consumer-visible YAML forms that become rejected (operator-confirmed 2026-12-01).** The
operator accepted the strict portable YAML subset as proposed: D1 to D5, including D2 (every
non-empty flow collection is rejected in YAML policies and rule packs). In both runtimes, with
the same error kinds, a YAML policy or rule pack is rejected when it holds:

1. a TAB, any other C0 control, DEL, a C1 control, `U+FFFE`, `U+FFFF`, an unpaired surrogate, a
   bare CR, or a second `U+FEFF` (A1);
2. a `\uD800..DFFF` or `\U0000D800..DFFF` escape (A2);
3. a line that starts with `?` or `:` (explicit or empty key, A3);
4. a `...` line (A4);
5. a quoted scalar that spans lines, ends in an escaped or doubled quote, or is followed by `#`
   (D1);
6. a non-empty flow collection (`[a, b]`, `{k: v}`), a multi-line `[]` / `{}`, or an empty
   one followed by `#` (D2);
7. a collection used as a key (D3);
8. a block scalar, `|` or `>` (D4);
9. an anchor or an alias (D5);
10. more than 64 nested collections (D6);
11. an explicit tag, including `!<>` (Gate C, unchanged in scope).

A rule pack written as one JSON object is rejected (item 6). JSON policy text (first non-space
code point `{`) is unaffected. The README (Task 002-37) cites this list and the rewrites: block
list, one-line quoted string, `\t` or `\U0001F600` in a double-quoted scalar, a leading `---`
only.

**Open questions for the operator.** None.
