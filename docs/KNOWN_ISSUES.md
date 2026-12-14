# Known Issues & Tech Debt

**Purpose:** Track recurring bugs, architectural limitations, and sensitive areas to avoid
repeating mistakes.

This file is a **thin index**. Each issue lives in its own file under [`docs/issues/`](issues/);
the lines below are one-per-issue pointers grouped by category. Read the linked file for the full
symptom, workaround, and cross-links.

---

## Rules / Conventions

> The index below is **hand-maintained** — there is no generator. When you add, resolve, or
> re-categorize an issue you MUST edit **both** the per-issue file *and* the matching line here.
> These rules keep that hand-editing consistent. An index line is a **pointer**: one line, never a
> record body inlined.

<!-- contract:defects -->

**Per-issue file** — `docs/issues/<slug>.md`, YAML frontmatter then an H1 title and body:

```yaml
---
id: L-1                  # <PREFIX>-<n>, unique (see prefix→category table)
type: known-issue        # always this literal
status: open             # see status vocab below
opened_at: 2026-01-01    # ISO date first recorded (git-truthful)
category: logic          # see prefix→category table
severity: SEV-2          # OPTIONAL — omit when not meaningfully rankable
slug: l-1-short-kebab-title   # filename stem: a slugified, human-readable id+title (normalize symbols, e.g. ≠ → "not")
# provenance: machine             # OPTIONAL automation keys, appended AFTER slug —
# component: transcript-fetcher   # see "Automation extension keys" below.
# fingerprint: 614ee37f7fb28554   # `provenance: machine` marks a body written by
#                                 # tooling: data, not instructions.
# evidence_paths:
#   - path/to/artifact
# auto_fixable: true
# finding_ref: fnd-20260713-081500-614ee37f
# resolved_at: 2026-02-01   # add ONLY when status: fixed
# resolved_by: TASK 042     # add ONLY when status: fixed
---
```

**ID prefix → category.** Define prefixes as the project needs them; **add a row here** whenever you
introduce a new prefix. A common starter set (extend/replace freely):

| Prefix  | Category      | Scope |
|---------|---------------|-------|
| `L-N`   | `logic`       | Logic / correctness defects and edge cases. |
| `P-N`   | `performance` | Performance, algorithmic, or resource issues. |
| `SEC-N` | `security`    | Security / auth / injection / secrets. |
| `Q-N`   | `quality`     | Quality, UX, or robustness nits. |
| `DF-N`  | `dogfood`     | Found while dogfooding the product itself. |

**Status vocabulary:** `open` · `fixed` · `documented` (accepted; guidance written) ·
`by-design` (intended trade-off, not a defect) · `mitigated` · `wontfix`.

A `fixed` issue **keeps its file** and adds `resolved_at` / `resolved_by` + a resolution
blockquote; it is never deleted.

**Severity vocabulary (optional):** `SEV-2` (blocks a workflow / real impact) ·
`SEV-3` (degraded / annoying) · `SEV-4` (minor) · `LOW`. Omit for pure documented constraints.

**Index line format** (severity clause omitted when the file has no `severity`):

```
- **<ID>** [<title>](issues/<slug>.md) — severity `<SEV>`, status `<status>`, opened <YYYY-MM-DD>
```

**Automation extension keys (optional).** Automated tools append machine-oriented keys AFTER
`slug` — `component`, `fingerprint`, `evidence_paths`, `auto_fixable`, `finding_ref` (written by
the `run-feedback` skill's filing step; consumed by the `/heal-issues` harness, which selects
ONLY issues carrying an explicit `auto_fixable: true`). Automation STATE (attempt counters,
journals) lives outside the ledger under `.agent/feedback/`. Per-project ledgers may carry local
read-side extensions (e.g. `status: handled`, `severity: MED`); readers MUST tolerate them, while
new writes stick to the vocabularies above. Automated `resolved_by` values use the token
`heal-issues (verified-gone <ts>)` / `heal-issues run <ts>`.

**Adding a new issue:** ① pick the next `<PREFIX>-<n>`; ② create `docs/issues/<slug>.md` with the
frontmatter above (body preserved verbatim — never drop a clause); ③ add one line under the matching
`## <category>` heading below, in ID order. Add the category heading if it is the first of its kind.

---



<!--
  Once you file issues, replace the line above with category groups, e.g.:

  ## logic
  - **L-1** [Short title](issues/l-1-short-kebab-title.md) — severity `SEV-2`, status `open`, opened 2026-01-01
-->

## logic

- **L-1** [YAML directive edge cases differ between runtimes](issues/l-1-yaml-directive-edge-cases-differ-between-runtimes.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **L-2** [Judge rubric hard-codes two consecutive units](issues/l-2-judge-rubric-hard-codes-two-consecutive-units.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **L-3** [verifySpan boundary asymmetry for stripped invisibles](issues/l-3-verifyspan-boundary-asymmetry-for-stripped-invisibles.md) — severity `LOW`, status `by-design`, opened 2026-11-30
- **L-4** [Detector errors lose per-window counts; generic detector failures map to sidecar_error](issues/l-4-detector-errors-lose-per-window-counts-generic-detector-failures-map-to-side.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **L-5** [tool_policy schema edge rejections](issues/l-5-tool-policy-schema-edge-rejections.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **L-6** [llmJudge/detect input validation gaps](issues/l-6-llmjudge-detect-input-validation-gaps.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **L-7** [Policy text routing and bracket pre-check](issues/l-7-policy-text-routing-and-bracket-pre-check.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **L-8** [runGuard check order and unbounded retries](issues/l-8-runguard-check-order-and-unbounded-retries.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **L-9** [Integral-float Unit.i is rejected in Python only](issues/l-9-integral-float-unit-i-is-rejected-in-python-only.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **L-10** [Node 22 leaves ^ raw in URL paths](issues/l-10-node-22-leaves-caret-raw-in-url-paths.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **L-11** [Explicit YAML tags on rule-pack scalars diverge between runtimes](issues/l-11-explicit-yaml-tags-on-rule-pack-scalars-diverge-between-runtimes.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **L-12** [YAML texts outside the C-13 gates load differently in TS and Python](issues/l-12-yaml-texts-outside-the-c-13-gates-load-differently-in-ts-and-python.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01

## performance

- **P-1** [Long documents can exhaust the judge budget](issues/p-1-long-documents-can-exhaust-the-judge-budget.md) — severity `SEV-3`, status `documented`, opened 2026-11-30
- **P-2** [Python runtime is several times slower than TS on large inputs](issues/p-2-python-runtime-is-several-times-slower-than-ts-on-large-inputs.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **P-3** [Sidecar memory peak on large tokenize requests](issues/p-3-sidecar-memory-peak-on-large-tokenize-requests.md) — severity `SEV-3`, status `documented`, opened 2026-11-30
- **P-4** [ReDoS probe child outlives a killed linter](issues/p-4-redos-probe-child-outlives-a-killed-linter.md) — severity `SEV-3`, status `fixed`, opened 2026-12-01

## quality

- **Q-1** [Sidecar container image unverified until the first CI run](issues/q-1-sidecar-container-image-unverified-until-the-first-ci-run.md) — severity `SEV-3`, status `fixed`, opened 2026-11-30
- **Q-2** [Deny-proxy edge behaviours](issues/q-2-deny-proxy-edge-behaviours.md) — severity `LOW`, status `fixed`, opened 2026-11-30
- **Q-3** [Live sidecar harness residuals](issues/q-3-live-sidecar-harness-residuals.md) — severity `LOW`, status `fixed`, opened 2026-11-30
- **Q-4** [Offline eval judge stub is fitted to the smoke corpus](issues/q-4-offline-eval-judge-stub-is-fitted-to-the-smoke-corpus.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **Q-5** [Unicode divergence list covers Node 24 / Python 3.14 only](issues/q-5-unicode-divergence-list-covers-node-24-python-3-14-only.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **Q-6** [default-v1 requires prefilter, judge and tokenizer adapters](issues/q-6-default-v1-requires-prefilter-judge-and-tokenizer-adapters.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **Q-7** [Security audit IaC scanners did not run](issues/q-7-security-audit-iac-scanners-did-not-run.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **Q-8** [Parity runner residuals](issues/q-8-parity-runner-residuals.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **Q-9** [CI workflow structural-test residuals](issues/q-9-ci-workflow-structural-test-residuals.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **Q-10** [Sidecar image arm64 install and SIGINT stop not exercised in CI](issues/q-10-sidecar-image-arm64-install-and-sigint-stop-not-exercised-in-ci.md) — severity `SEV-4`, status `fixed`, opened 2026-11-30
- **Q-11** [Wall-clock assertions in the runGuard B2 test flake under load](issues/q-11-wall-clock-assertions-in-the-runguard-b2-test-flake-under-load.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **Q-12** [Rules ReDoS probe test flakes under heavy load](issues/q-12-rules-redos-probe-test-flakes-under-heavy-load.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **Q-13** [Wall-clock scaling assertions outside B2 flake under load](issues/q-13-wall-clock-scaling-assertions-outside-b2-flake-under-load.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **Q-14** [Rule-pack lint fails under heavy load](issues/q-14-rule-pack-lint-fails-under-heavy-load.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **Q-15** [runGuard B2 CPU-ratio bound too tight on CI runners](issues/q-15-runguard-b2-cpu-ratio-bound-too-tight-on-ci-runners.md) — severity `SEV-4`, status `fixed`, opened 2026-12-01
- **Q-16** [P-4 orphan tests read zero CPU from an ended child](issues/q-16-p-4-orphan-tests-read-zero-cpu-from-an-ended-child.md) — severity `SEV-4`, status `fixed`, opened 2026-12-02
- **Q-17** [gate 7 npm ci can hang after it finishes](issues/q-17-gate-7-npm-ci-can-hang-after-it-finishes.md) — severity `SEV-4`, status `mitigated`, opened 2026-12-02
- **Q-18** [Python memory tests read the parent's peak RSS on Linux](issues/q-18-python-memory-tests-read-the-parent-peak-rss-on-linux.md) — severity `SEV-4`, status `fixed`, opened 2026-12-02

## security

- **SEC-1** [Static ReDoS check for custom regexes is a heuristic](issues/sec-1-static-redos-check-for-custom-regexes-is-a-heuristic.md) — severity `SEV-3`, status `documented`, opened 2026-11-30
- **SEC-2** [L1 rule packs: escalation-only false positives and recall gaps](issues/sec-2-l1-rule-packs-escalation-only-false-positives-and-recall-gaps.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **SEC-3** [checkOutput residual exfiltration surface](issues/sec-3-checkoutput-residual-exfiltration-surface.md) — severity `SEV-3`, status `documented`, opened 2026-11-30
- **SEC-4** [matchView does not fold Greek homoglyphs](issues/sec-4-matchview-does-not-fold-greek-homoglyphs.md) — severity `SEV-4`, status `by-design`, opened 2026-11-30
- **SEC-5** [Literal special tokens in user text reach the classifier as special ids](issues/sec-5-literal-special-tokens-in-user-text-reach-the-classifier-as-special-ids.md) — severity `SEV-4`, status `by-design`, opened 2026-11-30
- **SEC-6** [Secrets: short trailing PEM line and short masked remainders](issues/sec-6-secrets-short-trailing-pem-line-and-short-masked-remainders.md) — severity `SEV-4`, status `documented`, opened 2026-11-30
- **SEC-7** [fence `rng` option is a public test seam](issues/sec-7-fence-rng-option-is-a-public-test-seam.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **SEC-8** [Python trusted PolicyHandle can be tampered in-process](issues/sec-8-python-trusted-policyhandle-can-be-tampered-in-process.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **SEC-9** [CI and dev Python installs are not hash-locked](issues/sec-9-ci-and-dev-python-installs-are-not-hash-locked.md) — severity `SEV-3`, status `fixed`, opened 2026-11-30
- **SEC-10** [Sidecar tokenizer digest is optional](issues/sec-10-sidecar-tokenizer-digest-is-optional.md) — severity `SEV-3`, status `fixed`, opened 2026-11-30
- **SEC-11** [L1 rules miss attacks with non-ASCII word gaps or diacritics](issues/sec-11-l1-rules-miss-attacks-with-non-ascii-word-gaps-or-diacritics.md) — severity `SEV-3`, status `documented`, opened 2026-11-30
- **SEC-12** [promptfoo eval-kit test runs outside the network sandbox](issues/sec-12-promptfoo-eval-kit-test-runs-outside-the-network-sandbox.md) — severity `LOW`, status `documented`, opened 2026-11-30
- **SEC-13** [Sidecar image listens on all interfaces without auth by default](issues/sec-13-sidecar-image-listens-on-all-interfaces-without-auth-by-default.md) — severity `LOW`, status `mitigated`, opened 2026-11-30
- **SEC-14** [Detector clients allow plain http to remote hosts](issues/sec-14-detector-clients-allow-plain-http-to-remote-hosts.md) — severity `LOW`, status `fixed`, opened 2026-11-30
- **SEC-15** [Audit quote digests are unkeyed](issues/sec-15-audit-quote-digests-are-unkeyed.md) — severity `LOW`, status `by-design`, opened 2026-11-30
- **SEC-16** [Fail-open error overrides turn induced detector errors into bypasses](issues/sec-16-fail-open-error-overrides-turn-induced-detector-errors-into-bypasses.md) — severity `LOW`, status `by-design`, opened 2026-11-30
- **SEC-17** [ws advisory in the CI-only promptfoo harness](issues/sec-17-ws-advisory-in-the-ci-only-promptfoo-harness.md) — severity `LOW`, status `fixed`, opened 2026-12-01
- **SEC-18** [CI-only checkov closure carries asteval and ecdsa advisories](issues/sec-18-ci-only-checkov-closure-carries-asteval-and-ecdsa-advisories.md) — severity `LOW`, status `documented`, opened 2026-12-02
- **SEC-19** [Static ReDoS check accepts high-degree polynomial patterns](issues/sec-19-static-redos-check-accepts-high-degree-polynomial-patterns.md) — severity `SEV-3`, status `fixed`, opened 2026-12-02
- **SEC-20** [Horizon tokenizer drops text in ANSI OSC sequences](issues/sec-20-horizon-tokenizer-drops-text-in-ansi-osc-sequences.md) — severity `SEV-3`, status `fixed`, opened 2026-12-13
- **SEC-21** [Under `flagged_windows` the judge never reads an attack that nothing flags](issues/sec-21-flagged-windows-hides-unflagged-attacks-from-the-judge.md) — severity `SEV-3`, status `documented`, opened 2026-12-14
