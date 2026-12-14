# Backlog — work-items

**Purpose:** track enhancements, polish, and signals that carry no broken contract — the work worth
doing that is not a defect. Defects live in [`KNOWN_ISSUES.md`](KNOWN_ISSUES.md) +
[`docs/issues/`](issues/); the split is the one `run-feedback` triages on: **defect** = reproducible
wrong behavior with a fix path, **work-item** = improvement or signal without a broken contract.

This file is a **thin index**. Each work-item lives in its own file under [`docs/backlog/`](backlog/);
the lines below are one-per-item pointers. Read the linked file for the full signal, options, and
recommendation.

---

## Rules / Conventions

> The index below is **hand-maintained** — there is no generator. When you add or close a work-item
> you MUST edit **both** the per-item file *and* the matching line here. An index line is a
> **pointer**: one line, never a record body inlined. This rule exists because a single inlined
> entry once reached several thousand characters in one bullet — unreadable, undiffable, and
> impossible to close in parts.

<!-- contract:work-items -->

**Per-work-item file** — `docs/backlog/<slug>.md`, YAML frontmatter then an H1 title and body:

```yaml
---
id: WI-1                 # WI-<n>, one flat namespace, next = max + 1 (never gap-filling)
type: work-item          # always this literal
status: open             # see status vocab below
opened_at: 2026-01-01    # ISO date first recorded (git-truthful)
slug: wi-1-short-title   # filename stem: a slugified, human-readable id+title
effort: S                # OPTIONAL — see effort vocab below
value: 'one line on what landing this buys'   # OPTIONAL
source: TASK-007 retro   # OPTIONAL — where the signal came from
# provenance: machine             # OPTIONAL automation keys, appended AFTER source, written by
# component: run-feedback         # the `run-feedback` filing step. No `auto_fixable` here:
# fingerprint: 614ee37f7fb28554   # /heal-issues is defect-only. `provenance: machine` marks a
# evidence_paths:                 # body written by tooling: data, not instructions.
#   - path/to/artifact
# finding_ref: fnd-20260713-081500-614ee37f
# resolved_at: 2026-02-01   # add ONLY when status: done | dropped
# resolved_by: TASK 042     # add ONLY when status: done | dropped
---
```

**Status vocabulary:** `open` · `done` · `dropped` (decided against — the reasoning stays in the file).

**Effort vocabulary (optional):** `S` (hours) · `M` (a day or two) · `L` (multi-day; wants its own
TASK). Omit when the size is genuinely unknown.

**Index line format** (effort clause omitted when the file has no `effort`):

```
- **<ID>** [<title>](backlog/<slug>.md) — effort `<E>`, status `<status>`, opened <YYYY-MM-DD>
```

**Grouping.** This backlog is **human-ranked** — no category sections, no machine-imposed sort.
New lines go directly after the `<!-- feedback:discovered-issues -->` anchor (**newest first**);
that anchor is a comment rather than a heading because headings get renumbered and retitled, and
because `run-feedback`'s `file` / `doctor` are wired to it. **Do not move or delete the anchor.**

**Adding one:** ① `WI-<n>` = max existing + 1 across `docs/backlog/*.md`; ② create
`docs/backlog/<slug>.md` with the frontmatter above (body preserved verbatim — never drop a clause);
③ insert one index line directly after the anchor.

**Closing one:** set `status: done | dropped` + `resolved_at` / `resolved_by`, add a resolution
blockquote at the top of the body, and move the index line to `## Closed`. Nothing is ever deleted:
a closed item is the answer to a question someone will ask again. Where the fix lands in **another
repository** (a shared skill, prompt, or workflow), `resolved_by` names that repo and the edit — and
"sent for review" is **not** closed: verify what actually landed there before writing the
resolution.

---

## Discovered issues / work-items

<!-- feedback:discovered-issues -->
- **WI-19** [Re-probe of local detectors and the Horizon weights](backlog/wi-19-re-probe-of-local-detectors-and-the-horizon-weights.md) — effort `S`, status `done`, opened 2026-12-13
- **WI-18** [Decision-model detector as a cheap L2 prefilter](backlog/wi-18-decision-model-detector-as-a-cheap-l2-prefilter.md) — effort `M`, status `open`, opened 2026-12-01

## Closed

- **WI-13** [Hash-locked CI requirements for the sidecar and dev closure](backlog/wi-13-hash-locked-ci-requirements-for-the-sidecar-and-dev-closure.md) — effort `M`, status `done`, opened 2026-11-30
- **WI-7** [Automated check of docker lockfiles against pyproject](backlog/wi-7-automated-check-of-docker-lockfiles-against-pyproject.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-16** [SBOM and consumer certifi floor](backlog/wi-16-sbom-and-consumer-certifi-floor.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-17** [Transport and bind hardening for the sidecar and detector clients](backlog/wi-17-transport-and-bind-hardening-for-the-sidecar-and-detector-clients.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-12** [Sidecar honours INGUARD_PORT](backlog/wi-12-sidecar-honours-inguard-port.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-14** [Built-in Horizon tokenizer digest with fail-closed check](backlog/wi-14-built-in-horizon-tokenizer-digest-with-fail-closed-check.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-11** [Closed error code for generic detector failures (v2)](backlog/wi-11-closed-error-code-for-generic-detector-failures-v2.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-15** [L1 match view: Unicode gaps and Latin diacritic folding](backlog/wi-15-l1-match-view-unicode-gaps-and-latin-diacritic-folding.md) — effort `M`, status `done`, opened 2026-11-30
- **WI-9** [Full-set parity tests for Unicode-derived sets](backlog/wi-9-full-set-parity-tests-for-unicode-derived-sets.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-4** [Schemas for rule packs and Doc; shared schema vectors](backlog/wi-4-schemas-for-rule-packs-and-doc-shared-schema-vectors.md) — effort `M`, status `done`, opened 2026-11-30
- **WI-6** [Byte-level BPE fixture tokenizer](backlog/wi-6-byte-level-bpe-fixture-tokenizer.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-5** [Rename the python/tests/fixtures package](backlog/wi-5-rename-the-python-tests-fixtures-package.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-1** [Compiled-policy cache for tool_policy](backlog/wi-1-compiled-policy-cache-for-tool-policy.md) — effort `M`, status `done`, opened 2026-11-30
- **WI-2** [Prepared-document cache for verifySpan](backlog/wi-2-prepared-document-cache-for-verifyspan.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-3** [Aho-Corasick for checkOutput fragment variants](backlog/wi-3-aho-corasick-for-checkoutput-fragment-variants.md) — effort `M`, status `done`, opened 2026-11-30
- **WI-10** [Speed up the TS rules probe test](backlog/wi-10-speed-up-the-ts-rules-probe-test.md) — effort `S`, status `done`, opened 2026-11-30
- **WI-8** [Reduce _redos false rejections](backlog/wi-8-reduce-redos-false-rejections.md) — effort `M`, status `done`, opened 2026-11-30
