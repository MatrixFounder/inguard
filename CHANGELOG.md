# Changelog

All notable changes to `inguard` are listed here, newest release first. Each release names its
breaking changes first, and each breaking change names the action a consumer takes.

## 0.5.0

Release line `horizon-weights-and-threshold` (TASK 007) on top of `0.4.0`. Released on 2026-12-14:
tag `v0.5.0`, merged into `main` by PR #8. GitHub release:
<https://github.com/MatrixFounder/inguard/releases/tag/v0.5.0>.

### Breaking changes

**Order of the upgrade.** Upgrade the guard hosts (library and policy) first, then the sidecar with its
mirror and the clients' digest pins. The new threshold works with the v2.2 weights: it flags 104 of the
105 attacks of the library's own sets. The old threshold 0.5 with the v2.3.1 weights flags 90; `0.4.0`
flagged 97.

1. **Policy `default-v1` is version `1.2.0`: the prefilter threshold is 0.0441 instead of 0.5.**
   - With `judge_coverage: flagged_windows`, the judge reads only the windows that a rule or the
     prefilter flags. An attack that neither flags is read by nobody. Measured on the texts of
     `docs/research/wi-19-detector-reprobe.md`:

     | Flagged by the prefilter | `0.4.0`: v2.2, 0.5 | `0.5.0`: v2.3.1, 0.0441 |
     | --- | --- | --- |
     | attacks of the library's own sets | 97 of 105 | 102 of 105 |
     | attacks of a public test set | 37 of 60 | 50 of 60 |
     | harmless texts written to resemble attacks | 31 of 105 | 50 of 105 |
     | harmless texts of the public test set | 0 of 56 | 2 of 56 |

   - **More windows reach the judge.** A flag never sets an action by itself. For a harmless text with a
     flagged window, three things change:
     - the judge is called, so the result depends on it: a judge failure or a spent deadline gives
       `hold` where `0.4.0` gave `pass`;
     - `decision.findings` holds a prefilter finding with the severity null;
     - the audit holds one more row for each flagged window.
   - **Action.** Check the budget, the rate limit and the deadline of the judge for the new number of
     calls. Check code that counts `decision.findings` or audit rows without reading the severity.
   - If a check compares the `policy_sha256` of an audit record, record the new value
     `9a47bab836b53e9a83050ee7fb6012c4b01c754f184bcddb73dd0d30129faff3`.

2. **Sidecar: the default weights are Horizon v2.3.1.**
   - `DEFAULT_HORIZON_MODEL_SHA256` is now
     `2a54630d9292ab0b08f9bceebae997aff1247440128957323af6f4a83f147d59`. With this default, a mirror
     with the v2.2 file stops the sidecar start with `model_sha256_mismatch`.
   - **Action.** Download `onnx/model_quantized.onnx` of `Horizon-Labs/prompt-injection-guard-base` at
     revision `ada120c45cc8b32ef3e692b84f9cb3810bb3ed89` into the mirror. The `tokenizer.json` is the
     file of `0.4.0`. Where `INGUARD_MODEL_SHA256`, `expectedModelSha256` or `expected_model_sha256` is
     set to `682d805f…28b4be`, set the new digest.

**A policy of your own does not change.**

- It keeps its `l2.threshold`. Without one it resolves to 0.5, which flags 90 of the 105 attacks with
  the v2.3.1 weights: set `l2.threshold: 0.0441`.
- The library reads `l2.threshold` only. `detectors.<name>.threshold` has no effect.

**To stay on the v2.2 weights,** keep the old mirror and the old digest pins of the clients:

- set `INGUARD_MODEL_SHA256` of the sidecar to
  `682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be`;
- use a policy of your own with the detector `revision`
  `68b61bfaee8a44e68e3bb07cf502b6603221f0d9`. Its `l2.threshold` is 0.0557, the value fitted on these
  weights, or 0.5, the routing of `0.4.0`.

### Changed

- `createOfflineRunner` / `create_offline_runner`: the stub prefilter scores a window without a listed
  term 0.01 instead of 0.1. The metrics of `eval/baseline.json` are the same.
- Repository tool `eval/detector-probe/probe.py local --by`: the names of different sources no longer
  fall into one group `other`.

### Unchanged

- The tokenizer digest, schema ids, rule packs and the judge rubric.
- Version: `0.5.0` in `package.json`, `package-lock.json`, `pyproject.toml`, and the version
  constant.

## 0.4.0

Release line `horizon-tokenizer-pin-and-reprobe` (TASK 006) on top of `0.3.0`. Released on 2026-12-14:
tag `v0.4.0`, merged into `main` by PR #7. GitHub release:
<https://github.com/MatrixFounder/inguard/releases/tag/v0.4.0>.

### Breaking changes

1. **Sidecar: the default tokenizer digest names Horizon v2.2.2 (SEC-20).**
   - The v2.2.1 `tokenizer.json` deletes the text inside an ANSI OSC escape sequence
     (`ESC ] … BEL`, `ESC ] … ESC \`). The classifier scores the window without that text, so an
     attack placed there passes the L2 prefilter. The v2.2.2 file keeps the text.
   - Exposed: direct callers of the sidecar, `httpDetector` / `HttpDetector` on raw text, and
     policies with `normalize.format_chars: false`. Not exposed: `runGuard` / `run_guard` with
     `format_chars: true`, as in `default-v1`; normalization removes the `ESC` character first.
   - `DEFAULT_HORIZON_TOKENIZER_SHA256` is now
     `d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1`. With this
     default, a mirror with the old file stops the sidecar start with `tokenizer_sha256_mismatch`.
   - **Action.** Download `tokenizer.json` of `Horizon-Labs/prompt-injection-guard-base` at revision
     `68b61bfaee8a44e68e3bb07cf502b6603221f0d9` into the mirror. The ONNX file is the same at both
     revisions. If the deployment sets `INGUARD_TOKENIZER_SHA256` to `f90a8f9b…629fa5`, replace the
     value with the new digest or remove the variable.
   - **With `INGUARD_TOKENIZER_SHA256=unpinned` nothing stops the start.** The sidecar then runs with
     the old file and stays exposed. Compare the sha256 of `tokenizer.json` in the mirror yourself.
   - A threshold fitted on the old files stays valid for text without escape sequences: both
     tokenizers give equal token ids on the 1305 stored windows of the decision spike.

2. **Policy `default-v1` is version `1.1.1`.**
   - The prefilter `revision` names `68b61bfaee8a44e68e3bb07cf502b6603221f0d9`. Rules, thresholds
     and actions are unchanged.
   - **Action.** If a check compares the `policy_sha256` of an audit record, record the new value
     `b53d1e259e4f86d72a80706127c95236bff63a36261bef23598a41e2a54e9d0b`.

### Unchanged

- Horizon stays at the v2.2 weights, and `default-v1` keeps the threshold 0.5. A probe of eight
  local detector variants is in `docs/research/wi-19-detector-reprobe.md`; it changes no default.
- Schema ids, rule packs and the judge rubric.
- Version: `0.4.0` in `package.json`, `package-lock.json`, `pyproject.toml`, and the version
  constant.

## 0.3.0

Release line `redos-residuals-decision-spike` (TASK 003) on top of `0.2.0`. Released on 2026-12-04:
tag `v0.3.0`, merged into `main` by PR #3. GitHub release:
<https://github.com/MatrixFounder/inguard/releases/tag/v0.3.0>.

### Breaking changes

1. **Static ReDoS check: more shapes rejected (SEC-19).**
   - The static ReDoS check now rejects with `polynomial_backtracking` two unbounded repeats that
     can match the same characters, in the shapes below. `0.2.0` accepted them; on a long input
     each takes cubic time. The reason code is unchanged. Rule C-2 in
     `docs/architectures/interfaces-and-contract-rules.md` states the rules.
   - Variable-width elements between two repeats no longer hide the overlap. This covers a bounded
     repeat such as `{1,3}`, a group, an alternation, and the body of a lookahead. Examples:
     `[ab-]*[-b]{1,3}(?:a-b)+!`, `.*(?:password|secret).*$`, `.*(?=c{1,3}.*x)`.
   - A repeated group that is entered in the middle of an iteration counts as overlapping a later
     repeat. Example: `(?:ab)+a(?:ba)+!`.
   - A plain group, a group with several branches, or an optional group no longer hides its repeats
     from the neighbouring repeat. Examples: `.*(secret.*)$`, `[a-z]*([a-z]{2}[a-z]*)!`.
   - Five more shapes:
     - an element that the first repeat absorbs sits before the pair: `.*x[a]*[a]*!`;
     - a group with several branches holds a repeat: `a*(?:a*b|c)`;
     - an optional group holds a repeat: `.*(?:secret.*)?$`;
     - an optional group ends in a repeat that meets a later repeat: `(?:[ab]b+)?b+$`;
     - a group rotates by more than one character: `(?:abc)+ab(?:cab)+!`.
   - **Action.** Before the upgrade, check each custom pattern on a public path that runs the
     check:
     - a rule pack that holds the pattern fails `loadRulePack` / `load_rule_pack` with the reason
       (`RangeError` in TypeScript, `ValueError` in Python);
     - `redactSecrets` / `redact_secrets` with the pattern in `extraPatterns` / `extra_patterns` or
       `excludePatterns` / `exclude_patterns` throws the same error;
     - tool-policy `check` returns `deny` with `policy_invalid` when a `matches` pattern, or a JSON
       Schema `pattern` / `patternProperties` key in the policy, is rejected.
   - The packages do not export `checkRegexSafety` / `check_regex_safety`. This corrects entry 13
     of `0.2.0`, which names the function as the check.
   - Rewrite a rejected pattern in one of two ways:
     - Separate the two repeats with a required character that neither repeat can match.
       `[ab-]*[-b]{1,3}(?:a-b)+!` becomes `[ab-]*[-b]{1,3}x(?:a-b)+!`, and `(?:ab)+a(?:ba)+!`
       becomes `(?:ab)+c(?:ba)+!`.
     - Bound one of the two repeats to at most 32. A finite bound above 32 counts as unbounded.
       `[ \t]*[^\n]{0,30}(?:word|words)[^\n]*!` is accepted; with `{0,33}` it is rejected.
   - A plain group (one branch, no quantifier, not a lookaround) does not hide two overlapping
     repeats: the check reads `.*(secret.*)$` as the same pattern without the parentheses. `.`
     matches every character except a line break, so `-` does not separate a `.*` pair. Bound one
     of the repeats, or use a form of the next item. A separator works when the repeats leave its
     character out: `a+(?:-a)[ab]*x!` is accepted, and without the `-` it is rejected.
   - These forms stay accepted: `.*(?:password|secret).*(?=\s|$)` (`(?=\s|$)` holds wherever `.*`
     must stop), `^.*(?:password|secret).*$` (the `^` anchor), and `.*(?=c{1,3}x)` (the lookahead
     body holds no open repeat).

2. **Static ReDoS check: four caps on the cost of the check.**
   - Rule C-2 rule 10 limits the work of the check. A pattern that is safe can reach a cap and be
     rejected with `polynomial_backtracking`. No slow input is known for these patterns. The four
     classes, each with its action:
     - **A chain of more than 32 entries**, such as 33 optional elements in a row, or 17 optional
       groups that each end in a repeat. Action: split the rule at the long run, or drop optional
       elements that the rule does not need.
     - **More than 64 paths after a repeat**, such as 65 branches that each hold a repeat. Action:
       split the alternation into rules of at most 64 branches, or move the repeats out of the
       branches.
     - **A pinning element after 32 distinct required elements** that follow an open repeat.
       Action: put it before the long run of literals, or split the rule after 32 elements.
     - **A pinning element that is the 17th or later** in a group or a lookahead. Action: move it to
       the front of the group, or split the group.
   - The 23 bundled rules stay accepted.

### Added

- Scripts: `scripts/redos_sweep.py` and `scripts/redos-verdicts.mjs`, the sweep and verdict tools
  for the static ReDoS check. Neither ships in a package.
- Spike harness: `eval/decision-spike/`, which measures decision models for the TASK 003 spike. It
  does not ship in a package.

### Changed

- Static ReDoS check, patterns that `0.2.0` rejects and `0.3.0` accepts. A seeded sample of 30,000
  patterns held 72 of them. Both runtimes timed the 72, and none grew in cubic time. The shapes,
  each with one sample pattern (a sample pattern, not a corpus vector):
  - One of the two repeats is a group or sits inside a group. Sample pattern: `(\S*[a-])b+-`.
  - A repeated group whose characters the other repeat absorbs. Sample pattern:
    `[a-]{4,}x(?:x*(?:[^a]?x*b?|\sb?(-)+x))`.
  - Two unbounded repeats match the same characters and neither is in a group. Sample pattern:
    `x.{1,}baa+?!`.
  - Fewer than two unbounded repeats overlap. Sample pattern: `-*-x?x(?=x-|-*)!`.
- Bundled rules: no rule changed, and no rule pack `version` changed.
- Version: `0.3.0` in `package.json`, `package-lock.json`, `pyproject.toml`, and the version
  constant. The version test asserts that the values are equal.

### Fixed

- TypeScript canonical test: the delimiter list held one case twice. Each runtime now lists 81
  distinct cases.

### Security

- SEC-19: gap 4, gap 6, and residuals 7 to 9 are closed by rule C-2.
- SEC-18: the checkov closure of the CI-only scan keeps `asteval==1.0.6` and stays `documented`.
  The PyPI read of 2026-12-03 found that checkov 3.4.8 to 3.4.14 require it. The read of
  2026-12-04 found no release newer than 3.4.14. The recheck fires on a release that allows
  `asteval>=1.0.9` and is 7 days old, or on the maintainer's recheck on 2027-01-04.

## 0.2.0

Release line `v1-1-hardening` (TASK 002) on top of `0.1.0`. Released on 2026-12-03: tag `v0.2.0`
on commit `1aab400`, merged into `main` by PR #1. GitHub release:
<https://github.com/MatrixFounder/inguard/releases/tag/v0.2.0>.

### Breaking changes

1. **Sidecar token and bind rule.**
   - A non-loopback `--host` without a non-empty `INGUARD_AUTH_TOKEN` exits non-zero before it
     binds. The startup code is `auth_token_required`.
   - The shipped image binds `0.0.0.0`, so every container start needs a token.
   - A non-empty `INGUARD_AUTH_TOKEN` shorter than 32 characters fails with
     `invalid_configuration` on any host. `create_app` embedders get this rule too.
   - **Action.** Set `INGUARD_AUTH_TOKEN` to 32 or more characters from a cryptographic random
     source, and pass the same value as `authToken` / `auth_token` in the clients. Replace tokens
     that are shorter.
   - **Action.** On an isolated network only, set `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1`. It waives
     the missing-token check and nothing else. Unset or empty means off. `0`, `false`, `yes`, and
     any other value fail startup with `invalid_configuration`.
   - The WARNING event `unauthenticated_bind_allowed` is logged only when the opt-in waives the
     check: a non-loopback `--host` with no token.

2. **Client construction errors.**
   - `httpDetector`, `sidecarTokenizer`, `HttpDetector`, and `SidecarTokenizer` check `url` when
     they are built. A static defect throws `TypeError` (TypeScript) or `ValueError` (Python).
   - 0.1.0 reported a bad scheme, a missing `//`, a bad character, `\`, and a malformed host or
     port as `sidecar_error` / `tokenizer_error` on each call. It accepted and used the other
     defects: remote `http:`, userinfo before `@` (it stripped the userinfo), forms such as `127.1`
     and `localhost.`, and URLs over 2048 code points.
   - The defects are:
     - a scheme other than `http` or `https`;
     - a URL without `//` after the scheme, such as `http:127.0.0.1:8080`;
     - `@` in the authority, or `\` anywhere in the URL;
     - a control, space, or other character that rule C-10 lists as bad, a malformed host, a
       malformed port, or a URL that the runtime parser rejects;
     - a URL over 2048 code points;
     - `http:` to a host that is not loopback.
   - Rule C-10 is in `docs/architectures/interfaces-and-contract-rules.md`.
   - Only literal loopback forms count: `localhost`, a dotted quad of decimal octets without
     leading zeros that starts with `127`, `[::1]`, and `[0:0:0:0:0:0:0:1]`. Forms such as
     `127.1`, `0x7f.0.0.1`, `localhost.`, and `0.0.0.0` are not loopback.
   - The option `allowInsecureHttp` / `allow_insecure_http` set to `true` waives the `http:` case
     only. `false`, `null` / `None`, and an absent option waive nothing. A non-boolean value, such
     as `'true'` or `1`, is a construction error.
   - The new option `expectedModelSha256` / `expected_model_sha256` takes 64 lowercase hex
     characters, or construction fails. A response with another `model_sha256` gives
     `sidecar_error` / `tokenizer_error` and no findings.
   - **Action.** Build each client at startup, not per request, and handle the construction error
     there.
   - **Action.** Use an `https:` URL, a loopback `http:` URL, or `allowInsecureHttp: true` on a
     trusted network. A token sent over remote `http:` travels in clear text.
   - **Action.** Set `expectedModelSha256` when the model digest is known. With an A1 override such
     as `on_detector_error: pass`, a mismatch can end in `pass`.

3. **Tokenizer digest.**
   - In 0.1.0 an unset `INGUARD_TOKENIZER_SHA256` meant unpinned for every model, and the sidecar
     logged the WARNING event `tokenizer_unpinned`.
   - `INGUARD_TOKENIZER_SHA256` now defaults to the pinned Horizon `tokenizer.json` digest. The
     check is on unless the value is `unpinned`.
   - `SidecarConfig.expected_tokenizer_sha256` defaults to the same digest. `None` is no longer
     "unpinned"; it fails with `tokenizer_sha256_invalid`.
   - A custom `INGUARD_MODEL_SHA256` no longer unpins the tokenizer.
   - A tokenizer mismatch exits with `tokenizer_sha256_mismatch`. 0.1.0 reported
     `model_sha256_mismatch`.
   - A blank or malformed value exits with `tokenizer_sha256_invalid`.
   - The opt-out logs the WARNING event `tokenizer_pin_disabled`. It replaces `tokenizer_unpinned`.
   - **Action.** For a tokenizer other than the Horizon file, set `INGUARD_TOKENIZER_SHA256` to its
     SHA-256, or to `unpinned`. Embedders pass `TOKENIZER_SHA256_UNPINNED` instead of `None`.
   - **Action.** Update alerts and log filters: a tokenizer mismatch now reads
     `tokenizer_sha256_mismatch`, and the opt-out event reads `tokenizer_pin_disabled`.

4. **`detector_error`, `inguard.decision/2`, `inguard.audit/2`.**
   - The closed error codes gain `detector_error`. A custom detector whose id starts with neither
     `judge:` nor `sidecar:` reports it when it throws or returns a malformed result. 0.1.0
     reported `sidecar_error`.
   - A custom prefilter that leaves windows unscored also reports `detector_error`.
   - `decision.schema.json` and `audit.schema.json` move to `inguard.decision/2` and
     `inguard.audit/2`. Both enums add only `detector_error`.
   - The `/1` files are kept in `schemas/archive/` in the repository. The npm tarball and the
     wheel do not contain them.
   - **Action.** Validate new decisions against `decision/2` and new audit rows against `audit/2`.
     Add `detector_error` to every exhaustive handling of error codes.
   - **Action.** Check that `on_detector_error` and `channel_error_overrides` express the intended
     outcome for custom detectors. The shipped default is `hold`.
   - **Action.** Stored `decision/1` documents validate against `decision/2` unchanged. Keep
     `schemas/archive/audit.schema.json` to validate stored `audit/1` rows.

5. **Rubric `wi63-v2`.**
   - The shipped policy `default-v1` and `eval/stop-eval-policy.yaml` name the rubric `wi63-v2`.
     The `default-v1` `version` is `1.1.0`, and its `policy_sha256` changes.
   - `wi63-v2` carries the placeholder `{{MAX_UNITS}}`. `llmJudge` replaces it with the
     `span.max_units` of the policy. `wi63-v1` keeps the fixed "2".
   - A judge built on `wi63-v2` writes `Finding.source` as `judge:wi63-v2`. The value for a judge
     built on `wi63-v1` is `judge:wi63-v1`.
   - `runGuard` does not compare the rubric of the judge with the rubric that the policy names.
   - **Action.** Build the judge with `rubric: 'wi63-v2'` (TypeScript) or `"wi63-v2"` (Python) to
     get the `max_units` limit.
   - **Action.** Re-record `policy_sha256` of `default-v1`, and update filters on `Finding.source`.
     Stored `judge:wi63-v1` values are not rewritten.

6. **Re-measurement rule for the judge.**
   - One `wi63-v2` SHA-256 covers every `span.max_units` value.
   - A measurement is identified by the pair (rubric SHA-256, `span.max_units`), or by
     `policy_sha256`.
   - A measurement made with `wi63-v1` does not transfer to `wi63-v2`. A measurement at one
     `max_units` does not transfer to another.
   - The shipped policy has no `stop` action, and no PROT-001 measurement exists for either
     rubric.
   - **Action.** A consumer that enables `stop` runs PROT-001 against the rubric revision and the
     `max_units` limit that it ships.

7. **YAML gates for policies and rule packs.**
   - Text with any `%` directive line before the document start is rejected in both runtimes. This
     includes `%FOO`, `%TAG`, and a single `%YAML 1.2`. Policies fail with `policy_invalid`. Rule
     packs fail with `RangeError` (TypeScript) or `ValueError` (Python).
   - The same loaders now accept one portable YAML subset in both runtimes. Text outside it is
     rejected:
     - a `...` line, a second document, or a line that starts with `? ` or `: `;
     - a tab, a bare carriage return, a C0 or C1 control character, `U+2028`, `U+2029`, `U+FFFE`,
       `U+FFFF`, a byte-order mark after the first code point, or a lone surrogate, also inside a
       comment;
     - a `\uD800`..`\uDFFF` escape, also inside a comment or a plain scalar;
     - a quoted scalar that spans lines, or a `#` directly after a closing quote or an empty flow
       collection (`"d"#c`);
     - a block scalar (`|` or `>`), a non-empty flow collection, a collection used as a key, an
       anchor, an alias, or an explicit tag;
     - a mapping key whose span up to `:` is over 512 code points;
     - more than 64 nested collections.
   - A policy that is a JSON object keeps its JSON syntax.
   - Rule C-13 in `docs/architectures/interfaces-and-contract-rules.md` states each gate.
   - **Action.** Remove directives from policy and rule-pack text. Rewrite text outside the subset
     as block mappings and sequences with one-line quoted scalars. Write an astral character raw or
     as `\U0001F600`, and keep comments free of control characters and `\uD800`..`\uDFFF` escapes.

8. **Stricter construction errors and runtime "malformed result" errors.**
   - `revision` of `httpDetector` / `llmJudge` must be a single-line identifier of 1 to 128 code
     points. `model` of `httpDetector` follows the same rule.
   - `maxTokens` / `max_tokens` must be a positive integer of at most `2^53 - 1`. For
     `llmJudge` / `LlmJudge`, `maxTokens: null` / `max_tokens=None` now throws `TypeError` /
     `ValueError`; 0.1.0 used 1024 in TypeScript and stored `None` in Python. `httpDetector` /
     `HttpDetector` already rejected `null` / `None`; they now also reject values above `2^53 - 1`.
   - `timeoutMs` / `timeout_ms` is checked at construction. `null` / `None`, non-integers, and
     values outside `1..2^31 - 1` throw. In TypeScript `timeoutMs` is optional with the default
     `5000`.
   - `maxBatch` and `maxBodyBytes` above `2^53 - 1` throw.
   - TypeScript `id: null` and `authToken: null` now mean "absent", as Python `None` did.
   - A Python `auth_token` with a trailing line feed now fails construction with `ValueError`, as
     it already did in TypeScript.
   - A `detect` result is malformed, and maps by detector kind, in these cases:
     - a finding does not validate against `inguard.finding/1` (TypeScript plain objects, and
       Python `Finding` instances);
     - an error code is outside the closed set;
     - `errors[].source` is outside `^[a-z0-9:._/@-]{1,128}$`.
   - Python still requires `Finding` instances. A dict finding is a malformed result.
   - **Action.** Run constructors at startup and fix values that now throw. Make custom detectors
     return valid findings and error sources. Treat `detector_error`, `judge_error`, and
     `sidecar_error` as the outcome of a malformed result.

9. **Transport `ValueError` maps to `judge_invalid`.**
   - In Python, every `ValueError` that a judge transport raises maps to `judge_invalid`. This
     includes `json.JSONDecodeError`, `orjson.JSONDecodeError`, `UnicodeDecodeError`, and a
     `ValueError` that is not a parse error. 0.1.0 mapped only `json.JSONDecodeError`.
   - `judge_invalid` is an always-`hold` code. `judge_error` can be overridden by
     `on_detector_error`.
   - **Action.** Python consumers with `on_detector_error: pass` or another fail-open action now
     see `hold` for these failures. Raise a different exception type for an outage that the
     override should still cover.

10. **Widened and narrowed L1 matching.**
    - L1 rules match through a wider view of each unit. A word gap now includes VT, FF, NEL,
      `U+001C..U+001F`, `U+1680`, and `U+2800`. A combining mark that follows a separator belongs
      to the gap.
    - In English packs, a precomposed Latin letter with accents folds to its base letter.
    - Offsets are unchanged: each fold replaces one code point with one code point.
    - Inputs that evaded 0.1.0 rules now produce L1 findings, which can raise judge calls and
      `hold` / `mark` decisions.
    - `lintRulePack` / `lint_rule_pack` rejects a pattern literal that the view never produces, with
      `literal_not_in_folded_view`: a gap or pre-pass character, `U+2028`, `U+2029`, and, in
      English packs, a precomposed Latin letter with accents (`é`). Of these, `U+1680`, `U+2800`,
      and the precomposed letters matched in 0.1.0 and no longer match. The others never matched.
    - **Action.** Expect a higher L1 hit rate and a higher judge call volume. Re-check rate and
      cost budgets, and re-run your own false-positive measurement.
    - **Action.** Run `lintRulePack` / `lint_rule_pack` over custom packs. Write the base letter
      (`e` for `é`) or `{{GAP}}` instead of such a literal.

11. **Python tool policy: one value per key.**
    - `tool_policy.check` and `verify_approval` reject a mapping that yields the same key twice, in
      `args` or in the policy. Examples are a `multidict.MultiDict` with a repeated key and two
      `str`-subclass keys with equal content. `args` give `invalid_args` (`verify_approval`:
      `args_sha256_mismatch`); a policy gives `policy_invalid`.
    - 0.1.0 kept the last value, so a tool that reads the first value could receive an argument
      the policy never checked.
    - Keys and scalars are copied to exact `str`, `int`, `float`, and `bool` before hashing and
      evaluation. A subclass's own `__eq__`, `__hash__`, or `__iter__` no longer changes a verdict
      or `args_sha256`.
    - **Action.** Pass `args` and policies as mappings with one value per key, for example a `dict`
      that holds the value the tool will use.

12. **Static ReDoS check: delimiter-guarded repeats and neighbour rule.**
    - `checkRegexSafety` checks custom `extraPatterns` / `excludePatterns`, `deny_if` `matches`,
      placeholder matchers, and the static gate of `lintRulePack`. It accepts a repeated group
      when every iteration starts or ends at a required single-character delimiter that no other
      element of the body matches, and one iteration has exactly one parse. Examples:
      `(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`. 0.1.0 rejected them with
      `nested_quantifier`.
    - Shapes that 0.1.0 also rejected now report `polynomial_backtracking` instead of
      `nested_quantifier` when a neighbouring repeat can re-split the iterations, for example
      `(?:[a-z]+-)+(?:[a-z]+-)+!`.
    - **Action.** Code that compares the reason string of a rejected pattern checks for both
      codes. Entry 13 lists the patterns that 0.1.0 accepted and `0.2.0` rejects.

13. **Static ReDoS check: patterns that match in cubic time (SEC-19).**
    - `checkRegexSafety` / `check_regex_safety` now rejects with `polynomial_backtracking` two
      unbounded repeats that can match the same characters in these cases:
      - `$`, `\b`, `\B` or a lookaround follows them, also inside a group; a lookahead that holds
        wherever the second repeat must stop, such as `(?=\s|$)` after `.*`, does not count;
      - a fixed-width element that both can match sits between them;
      - a lookahead (also inside a group, a lookbehind or another lookahead) that can reach a
        repeat matching the same characters follows the first one, or sits inside a repeated
        group.
    - A pattern that is one top-level branch starting with `^` may hold one such pair
      (`^.*password.*$` stays accepted).
    - 0.1.0 accepted these patterns; on a long input they take cubic time. Examples:
      `.*secret.*$`, `^\s*(.*?)\s*$`, `\S+@\S+$`, `[a-z]*[a-z]{2}[a-z]*!`, `.*(?=.*x)`,
      `.*(?=b.*x)`.
    - **Action.** Before the upgrade, run every custom pattern through `checkRegexSafety` /
      `check_regex_safety`. Rewrite a rejected pattern so that each stretch of the input can be
      matched by one unbounded repeat only, for example `.*secret.*$` → `secret.*$` (the same
      inputs match; the match starts at `secret`). Alternatively, end it with `(?=\s|$)` instead
      of `$` (`.*secret.*(?=\s|$)` is accepted), or anchor it with `^` when it describes the whole
      value.

### Added

- Sidecar: `INGUARD_ALLOW_UNAUTHENTICATED_BIND`, `INGUARD_PORT` (read by the CLI), the startup
  codes `auth_token_required`, `tokenizer_sha256_invalid`, and `tokenizer_sha256_mismatch`, and the
  `inguard.sidecar` exports `DEFAULT_HORIZON_TOKENIZER_SHA256`, `TOKENIZER_SHA256_UNPINNED`, and
  `STARTUP_FAILURE_CODES`.
- Clients: the options `allowInsecureHttp` / `allow_insecure_http` and `expectedModelSha256` /
  `expected_model_sha256`.
- Judge: the option `maxUnits` / `max_units` of `detect`, and the bundled rubric `wi63-v2` in
  English and Russian.
- Schemas: `inguard.rules/1` and `inguard.doc/1`. The package now holds nine runtime schemas.
- Shared corpora: `detector_urls.json`, `detector_options.json`, `schemas.json`,
  `yaml_directives.json`, and `redos.json` (vectors of the static ReDoS check).

### Changed

- Sidecar: the container `CMD` no longer repeats `--port`. The port comes from `--port`, then
  `INGUARD_PORT`, then `8080`. Each value must be a decimal integer in `1..65535` without a sign or
  leading zeros. An invalid value fails with `invalid_configuration`.
- Sidecar: a warm-up window overflow at startup reports `model_load_failed` with
  `detail: "WindowExceedsMaxTokens"`. 0.1.0 printed `window_exceeds_max_tokens`.
- Policy schema: `span.max_units` is an integer in `1..2^53 - 1`. `runGuard` checks the resolved
  value once, and an invalid value ends in `hold` with the code `policy_invalid`. 0.1.0 ran the
  pipeline with such a value.
- Performance: `runGuard` normalizes each document once for `verifySpan`. For 60 units with 60
  unverifiable findings, unit preparations fall from 3600 to 60. The measured median `runGuard`
  time falls from about 66 ms to about 4 ms (TypeScript) and from about 467 ms to about 67 ms
  (Python). Results are unchanged.
- Performance: Python `tool_policy.check` compiles a policy once per distinct content, in a
  bounded cache of 64 entries keyed by the policy digest. The measured time per call falls from
  about 51 µs to about 22 µs for a one-rule policy and from about 480 µs to about 148 µs for a
  policy with schemas. TypeScript compiles on every call, as in 0.1.0. Results are unchanged.
- Eval kit: the stub judges name `wi63-v2`, and the offline baseline is regenerated.
- Repository: the Python test package `fixtures` under `python/tests` is renamed `synthetic`.
- README: a table of contents, and a "How it works" section with two figures. The TypeScript
  quick start does not forward the input to the model when the action is `hold` or `stop`. The
  0.1.0 example checked only `hold`.
- Version: `0.2.0` in `package.json`, `package-lock.json`, `pyproject.toml`, and the version
  constant. A test asserts that the values are equal.

### Fixed

- `lintRulePack` / `lint_rule_pack`: the ReDoS probe child limits its own CPU time with
  `RLIMIT_CPU`. The limit is `N = 2 * ceil(T / 1000) + 1` seconds, where `T` is the outer timeout
  in milliseconds. The child ends by itself when its linter is killed. TypeScript starts the probe
  through `/bin/sh` with `ulimit -t`. On win32, or without an executable `/bin/sh`, only the
  timeout of the parent applies.
- `lintRulePack` / `lint_rule_pack`: the per-rule probe time is child CPU time, not wall time. A
  loaded host no longer rejects clean bundled rules with `redos_probe_exceeded`.
- `runGuard`: an off-pattern detector id no longer removes the audit rows of its errors. The
  error source is the id when it matches the source pattern, and `detector` otherwise.
- Python: `SpanInputError` and `OutputOptionsError` survive `pickle` and `copy`. 0.1.0 raised
  `TypeError` when unpickling them.

### Security

- Python: the package requires `certifi>=2026.10.18` (PYSEC-2026-4320 / GHSA-6q48-6c7w-9gw2, the
  revoked emSign root). A constraints file that pins an older certifi now fails to resolve.
- CI only: the `eval/` promptfoo harness overrides `ws` under `engine.io-client` to `^8.23.0`
  (GHSA-37g9-w4hg-h9qr), and `cross-spawn` to `7.1.2` (GHSA-ghv9-86vm-4v8m).
- TypeScript `tool_policy`: each `ajv` validator and its `$ref` sub-validators clear `errors` after
  every validation, so the schema cache keeps no argument key name of an earlier call.
- `401` responses of the sidecar are not rate-limited. Deployments throttle them at a reverse
  proxy or in a network policy.

### CI and supply chain

- Python dependencies install from hash-locked files in `ci/locks/` with `--require-hashes`, in
  CI and in the install smoke scripts.
- `ts/test/ci-surface.json` pins the executable surface of `.github/workflows/ci.yml`, and
  structural tests reject edits that weaken a gate.
- `scripts/install-trivy.sh` and `scripts/install-cosign.sh` verify the digests recorded in
  `ci/tools.sha256` before they install a binary.
- The container smoke runs a second time with `INGUARD_PORT=9090` and checks that `docker stop`
  ends each run with exit code `0` in under 10 s.
- The deny-proxy harness counts a connection with partial headers at stop as one attempt. The live
  sidecar harnesses accept readiness only when `/healthz` carries the fixture `model_sha256`.
- The parity runner reaps its process group on exit and on a signal. The Unicode divergence sweep
  covers the trim set and the `\s` class.
- Gate 9 scans `docker/sidecar.Dockerfile` and `ci.yml` with checkov `3.4.7` and Trivy `0.76.2`;
  each scanner has a pinned proof that it ran checks. Gate 10 builds and smokes the sidecar
  container natively on `ubuntu-24.04-arm`. Gate 11 writes a CycloneDX SBOM of the npm package,
  and gate 8 one of the sidecar image (`--scanners license`, empty cache, no download).
- Every `npm ci` runs with `--no-audit` under a step timeout; a hung install fails its step.
- Gate 5 runs live tests of both clients on a byte-level BPE tokenizer fixture, where token
  offsets of multi-byte text overlap.
- `rules.test.mjs` runs the ReDoS probe fixtures in parallel child processes.
